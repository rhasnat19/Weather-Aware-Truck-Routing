import itertools
from datetime import UTC, datetime, timedelta, timezone

import pytest

from apps.routing.domain.checkpoints import (
    END_TOLERANCE_MILES,
    checkpoint_miles,
    forecast_step,
    plan_checkpoints,
    span_boundaries,
)
from apps.routing.domain.geometry import measure_route
from apps.routing.tests.domain.synthetic import (
    exact_line,
    road_like_route,
    route_through,
    straight_points,
)

DEPARTURE = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
TENS_TO_100 = tuple(float(m) for m in range(0, 101, 10))


@pytest.mark.parametrize(
    ("length", "interval", "expected"),
    [
        (100.0, 10, TENS_TO_100),
        (100.0 + 1e-9, 10, (*TENS_TO_100[:-1], 100.0 + 1e-9)),
        (100.0 + 2 * END_TOLERANCE_MILES, 10, (*TENS_TO_100, 100.0 + 2 * END_TOLERANCE_MILES)),
        (100.0 - 1e-9, 10, (*TENS_TO_100[:-1], 100.0 - 1e-9)),
        (95.0, 10, (*TENS_TO_100[:-1], 95.0)),
        (7.0, 10, (0.0, 7.0)),
        (25.0, 25, (0.0, 25.0)),
        (50.5, 25, (0.0, 25.0, 50.0, 50.5)),
        (149.0, 50, (0.0, 50.0, 100.0, 149.0)),
    ],
    ids=[
        "exact-multiple",
        "a-hair-over",
        "just-past-the-hair",
        "a-hair-under",
        "remainder",
        "shorter-than-interval",
        "exactly-one-interval",
        "half-mile-tail",
        "fifty-mile-interval",
    ],
)
def test_checkpoints_sit_at_zero_every_interval_and_the_destination(
    length: float, interval: int, expected: tuple[float, ...]
) -> None:
    assert checkpoint_miles(length, interval) == expected


@pytest.mark.parametrize("interval", [10, 25, 50])
@pytest.mark.parametrize("length", [1.0, 9.999, 10.0, 24.9, 50.0, 50.000001, 333.3, 1000.0])
def test_spacing_is_positive_and_never_exceeds_the_interval(length: float, interval: int) -> None:
    miles = checkpoint_miles(length, interval)

    gaps = [b - a for a, b in itertools.pairwise(miles)]
    assert all(0 < gap <= interval + END_TOLERANCE_MILES for gap in gaps)
    assert (miles[0], miles[-1]) == (0.0, length)


@pytest.mark.parametrize(("length", "interval"), [(0.0, 10), (-1.0, 10), (10.0, 0)])
def test_checkpoint_miles_need_a_positive_length_and_interval(length: float, interval: int) -> None:
    with pytest.raises(ValueError, match="must be positive"):
        checkpoint_miles(length, interval)


def road_route_checkpoints(interval: int = 10) -> tuple[float, float, list[float], list[float]]:
    route = road_like_route(length_miles=123.0, count=1_800, seed=9)
    line = measure_route(route.points, route.times_s)
    sites = plan_checkpoints(line, interval_miles=interval, departure=DEPARTURE)
    times = [site.drive_time_s for site in sites]
    return line.length_miles, line.travel_time_s, [s.mile for s in sites], times


def test_drive_times_rise_from_zero_to_the_travel_time() -> None:
    _, travel_time_s, _, times = road_route_checkpoints()

    assert times[0] == 0.0
    assert times[-1] == travel_time_s
    assert all(b > a for a, b in itertools.pairwise(times))


def test_checkpoint_eta_and_position_come_from_the_providers_times_and_points() -> None:
    route = road_like_route(length_miles=123.0, count=1_800, seed=9)
    line = measure_route(route.points, route.times_s)

    sites = plan_checkpoints(line, interval_miles=25, departure=DEPARTURE)

    for site in sites:
        assert site.drive_time_s == round(line.time_at(site.mile))
        assert site.eta == DEPARTURE + timedelta(seconds=round(line.time_at(site.mile)))
        assert site.point == line.point_at(site.mile)
    assert sites[0].eta == DEPARTURE
    assert sites[-1].eta == DEPARTURE + timedelta(seconds=line.travel_time_s)


def test_etas_on_a_road_route_are_whole_seconds() -> None:
    route = road_like_route(length_miles=123.0, count=1_800, seed=9)
    line = measure_route(route.points, route.times_s)

    sites = plan_checkpoints(line, interval_miles=10, departure=DEPARTURE)

    assert all(site.eta.microsecond == 0 for site in sites)


@pytest.mark.parametrize(
    ("drive_s", "eta", "step"),
    [
        (
            3_599.6,
            datetime(2026, 12, 14, 13, 0, 0, tzinfo=UTC),
            datetime(2026, 12, 14, 13, tzinfo=UTC),
        ),
        (
            3_600.4,
            datetime(2026, 12, 14, 13, 0, 0, tzinfo=UTC),
            datetime(2026, 12, 14, 13, tzinfo=UTC),
        ),
        (
            3_600.6,
            datetime(2026, 12, 14, 13, 0, 1, tzinfo=UTC),
            datetime(2026, 12, 14, 14, tzinfo=UTC),
        ),
    ],
    ids=["0.4s-before-the-hour", "0.4s-after-the-hour", "0.6s-after-the-hour"],
)
def test_an_eta_is_the_drive_time_to_the_nearest_second_and_its_step_follows_it(
    drive_s: float, eta: datetime, step: datetime
) -> None:
    line = exact_line((0.0, 10.0, 20.0), (0.0, drive_s, 7_200.0))

    site = plan_checkpoints(line, interval_miles=10, departure=DEPARTURE)[1]

    assert (site.mile, site.drive_time_s, site.eta) == (10.0, round(drive_s), eta)
    assert forecast_step(site.eta) == step


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_spans_tile_the_route_and_contain_their_checkpoint(interval: int) -> None:
    route = road_like_route(length_miles=123.0, count=1_800, seed=9)
    line = measure_route(route.points, route.times_s)

    sites = plan_checkpoints(line, interval_miles=interval, departure=DEPARTURE)

    assert sites[0].span_start_mile == 0.0
    assert sites[-1].span_end_mile == line.length_miles
    for before, after in itertools.pairwise(sites):
        assert before.span_end_mile == after.span_start_mile == (before.mile + after.mile) / 2
    assert all(s.span_start_mile <= s.mile <= s.span_end_mile for s in sites)
    assert all(s.span_start_mile < s.span_end_mile for s in sites)
    assert span_boundaries(sites) == tuple(s.span_end_mile for s in sites[:-1])


def test_a_route_shorter_than_one_interval_has_origin_and_destination_only() -> None:
    line = route_through(straight_points(miles=7.0, count=12))

    sites = plan_checkpoints(line, interval_miles=10, departure=DEPARTURE)

    assert [s.mile for s in sites] == [0.0, line.length_miles]
    assert span_boundaries(sites) == (line.length_miles / 2,)


def test_etas_are_utc_whatever_the_departure_offset() -> None:
    line = route_through(straight_points(miles=30.0, count=4))
    local = DEPARTURE.astimezone(timezone(timedelta(hours=-6)))

    sites = plan_checkpoints(line, interval_miles=10, departure=local)

    assert all(site.eta.tzinfo is UTC for site in sites)
    assert sites[0].eta == DEPARTURE


def test_a_departure_without_an_offset_is_refused() -> None:
    line = route_through(straight_points(miles=30.0, count=4))

    with pytest.raises(ValueError, match="timezone-aware"):
        plan_checkpoints(line, interval_miles=10, departure=datetime(2026, 12, 14, 12, 0))


@pytest.mark.parametrize(
    ("moment", "step"),
    [
        (datetime(2026, 12, 14, 13, 59, tzinfo=UTC), datetime(2026, 12, 14, 14, 0, tzinfo=UTC)),
        (datetime(2026, 12, 14, 14, 0, tzinfo=UTC), datetime(2026, 12, 14, 14, 0, tzinfo=UTC)),
        (datetime(2026, 12, 14, 14, 0, 1, tzinfo=UTC), datetime(2026, 12, 14, 15, 0, tzinfo=UTC)),
        (
            datetime(2026, 12, 14, 14, 0, 0, 1, tzinfo=UTC),
            datetime(2026, 12, 14, 15, 0, tzinfo=UTC),
        ),
        (datetime(2026, 12, 14, 14, 30, tzinfo=UTC), datetime(2026, 12, 14, 15, 0, tzinfo=UTC)),
        (datetime(2026, 12, 31, 23, 30, tzinfo=UTC), datetime(2027, 1, 1, 0, 0, tzinfo=UTC)),
        (
            datetime(2026, 12, 14, 10, 30, tzinfo=timezone(-timedelta(hours=3, minutes=30))),
            datetime(2026, 12, 14, 14, 0, tzinfo=UTC),
        ),
        (
            datetime(2026, 12, 14, 10, 31, tzinfo=timezone(-timedelta(hours=3, minutes=30))),
            datetime(2026, 12, 14, 15, 0, tzinfo=UTC),
        ),
    ],
    ids=[
        "13:59",
        "14:00",
        "14:00:01",
        "14:00:00.000001",
        "14:30",
        "new-year",
        "minus-0330-on-the-hour",
        "minus-0330-past-the-hour",
    ],
)
def test_forecast_step_is_the_one_stamped_at_the_end_of_the_hour(
    moment: datetime, step: datetime
) -> None:
    aligned = forecast_step(moment)

    assert aligned == step
    assert aligned.tzinfo is UTC


def test_forecast_step_refuses_a_naive_time() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        forecast_step(datetime(2026, 12, 14, 14, 30))
