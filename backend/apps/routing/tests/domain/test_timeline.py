import itertools
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from apps.routing.domain.checkpoints import forecast_step, plan_checkpoints
from apps.routing.domain.geometry import LatLon, haversine_miles, measure_route
from apps.routing.domain.plan import SLIDER_HOURS
from apps.routing.domain.timeline import slider_steps, truck_positions
from apps.routing.tests.domain.synthetic import exact_line, route_through, straight_points

DEPARTURE = datetime(2026, 12, 14, 12, 30, tzinfo=UTC)


def test_slider_steps_align_every_hour_like_a_checkpoint() -> None:
    steps = slider_steps(DEPARTURE)

    assert len(steps) == SLIDER_HOURS
    assert steps[0] == datetime(2026, 12, 14, 13, 0, tzinfo=UTC)
    assert steps == tuple(
        forecast_step(DEPARTURE + timedelta(hours=h)) for h in range(SLIDER_HOURS)
    )
    assert all(b - a == timedelta(hours=1) for a, b in itertools.pairwise(steps))


def test_slider_steps_are_real_hours_across_a_clock_change() -> None:
    # 00:30 CST is 06:30 UTC; Chicago's clocks jump from 02:00 to 03:00 that night.
    departure = datetime(2026, 3, 8, 0, 30, tzinfo=ZoneInfo("America/Chicago"))

    steps = slider_steps(departure)

    assert steps[:5] == tuple(datetime(2026, 3, 8, hour, tzinfo=UTC) for hour in range(7, 12))
    assert all(step.tzinfo is UTC for step in steps)


def test_slider_steps_refuse_a_naive_departure() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        slider_steps(datetime(2026, 12, 14, 12, 30))


def test_the_truck_moves_by_the_providers_times_not_a_constant_speed() -> None:
    points = straight_points(miles=150.0, count=4)
    segment = haversine_miles(points[0], points[1])
    line = route_through(points, mph=[20.0, 40.0, 60.0])
    sites = plan_checkpoints(line, interval_miles=25, departure=DEPARTURE)

    positions = truck_positions(line, checkpoints=sites)

    # 50-mile segments take 2.5 h, 1.25 h and 50 min; a steady 32.7 mph would be at 98 mi by 3 h.
    assert positions[1].mile == pytest.approx(20.0, rel=1e-4)
    assert positions[2].mile == pytest.approx(40.0, rel=1e-4)
    assert positions[3].mile == pytest.approx(segment + 20.0, rel=1e-4)
    assert positions[4].mile == pytest.approx(2 * segment + 15.0, rel=1e-4)


def test_hour_zero_is_the_origin_and_the_first_checkpoint() -> None:
    line = route_through(straight_points(miles=150.0, count=4))
    sites = plan_checkpoints(line, interval_miles=25, departure=DEPARTURE)

    first = truck_positions(line, checkpoints=sites)[0]

    assert (first.hour, first.mile, first.point, first.arrived) == (0, 0.0, line.points[0], False)
    assert first.checkpoint_index == 0


def test_arrived_turns_true_exactly_at_the_travel_time() -> None:
    points = [LatLon(40.0, -100.0), LatLon(40.0, -99.0)]
    line = measure_route(points, [0.0, 7_200.0])
    sites = plan_checkpoints(line, interval_miles=10, departure=DEPARTURE)

    positions = truck_positions(line, checkpoints=sites)

    assert [p.arrived for p in positions[:4]] == [False, False, True, True]
    assert positions[1].mile == pytest.approx(line.length_miles / 2)


def test_an_arrived_truck_stays_at_the_destination_and_its_checkpoint() -> None:
    line = route_through(straight_points(miles=60.0, count=7), mph=60.0)
    sites = plan_checkpoints(line, interval_miles=25, departure=DEPARTURE)

    positions = truck_positions(line, checkpoints=sites)

    for position in positions[1:]:
        assert position.arrived
        assert (position.mile, position.point) == (line.length_miles, line.points[-1])
        assert position.checkpoint_index == len(sites) - 1


def test_the_nearest_checkpoint_is_the_one_whose_span_holds_the_truck() -> None:
    line = route_through(straight_points(miles=200.0, count=9), mph=40.0)
    sites = plan_checkpoints(line, interval_miles=50, departure=DEPARTURE)

    positions = truck_positions(line, checkpoints=sites)

    # Miles 0, 40, 80, 120, 160, then arrived; spans change at 25, 75, 125 and 175 miles.
    assert [p.checkpoint_index for p in positions[:6]] == [0, 1, 2, 2, 3, 4]
    assert all(b.mile >= a.mile for a, b in itertools.pairwise(positions))


def test_a_truck_exactly_on_a_stretch_boundary_takes_the_later_checkpoint() -> None:
    # Checkpoints at 0, 50 and 100 mi; the first stretch ends at mile 25, reached after 1 h.
    line = exact_line((0.0, 25.0, 100.0), (0.0, 3_600.0, 10_800.0))
    sites = plan_checkpoints(line, interval_miles=50, departure=DEPARTURE)

    after_one_hour = truck_positions(line, checkpoints=sites)[1]

    assert after_one_hour.mile == sites[0].span_end_mile == 25.0
    assert after_one_hour.checkpoint_index == 1


def test_truck_positions_need_checkpoints() -> None:
    line = route_through(straight_points(miles=60.0, count=3))

    with pytest.raises(ValueError, match="checkpoints"):
        truck_positions(line, checkpoints=())
