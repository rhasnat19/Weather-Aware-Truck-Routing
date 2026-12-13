import itertools
import math

import pytest

from apps.routing.domain.geometry import (
    LatLon,
    destination_point,
    even_marks,
    haversine_miles,
    initial_bearing_deg,
    measure_route,
    points_along,
)
from apps.routing.tests.domain.synthetic import road_like_route, route_through, straight_points

EQUATOR = [LatLon(0.0, 0.0), LatLon(0.0, 1.0), LatLon(0.0, 2.0)]
DEGREE_MILES = haversine_miles(LatLon(0.0, 0.0), LatLon(0.0, 1.0))


def test_walk_adds_haversine_miles_point_by_point() -> None:
    points = [LatLon(41.878, -87.630), LatLon(41.525, -88.082), LatLon(40.484, -88.994)]

    line = route_through(points)

    expected = list(
        itertools.accumulate(haversine_miles(a, b) for a, b in itertools.pairwise(points))
    )
    assert line.miles == pytest.approx([0.0, *expected], abs=1e-9)
    assert line.length_miles == pytest.approx(expected[-1], abs=1e-9)


def test_travel_time_is_the_providers_last_time_in_whole_seconds() -> None:
    line = measure_route(EQUATOR, [0.0, 1800.2, 3600.4])

    assert line.travel_time_s == 3600
    assert line.times_s[-1] == 3600.0
    assert line.times_s[1] == pytest.approx(1800.2 * 3600 / 3600.4)


@pytest.mark.parametrize(
    ("points", "times", "message"),
    [
        (EQUATOR[:1], [0.0], "at least two points"),
        (EQUATOR, [0.0, 10.0], "one entry per point"),
        (EQUATOR, [5.0, 10.0, 20.0], "start at 0"),
        (EQUATOR, [0.0, 20.0, 10.0], "never decrease"),
        (EQUATOR, [0.0, math.nan, 20.0], "never decrease"),
        (EQUATOR, [0.0, 0.2, 0.4], "at least one second"),
        ([EQUATOR[0], EQUATOR[0]], [0.0, 10.0], "positive length"),
    ],
    ids=[
        "one-point",
        "short-times",
        "late-start",
        "time-goes-back",
        "nan-time",
        "no-time",
        "no-length",
    ],
)
def test_measure_route_rejects_malformed_provider_routes(
    points: list[LatLon], times: list[float], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        measure_route(points, times)


@pytest.mark.parametrize(
    ("mile", "expected"),
    [
        (-5.0, LatLon(0.0, 0.0)),
        (0.0, LatLon(0.0, 0.0)),
        (DEGREE_MILES / 4, LatLon(0.0, 0.25)),
        (DEGREE_MILES * 1.5, LatLon(0.0, 1.5)),
        (DEGREE_MILES * 2, LatLon(0.0, 2.0)),
        (DEGREE_MILES * 3, LatLon(0.0, 2.0)),
    ],
    ids=["before-start", "start", "inside-first", "inside-second", "end", "past-end"],
)
def test_point_at_interpolates_inside_its_segment(mile: float, expected: LatLon) -> None:
    point = route_through(EQUATOR).point_at(mile)

    assert (point.lat, point.lon) == pytest.approx((expected.lat, expected.lon), abs=1e-9)


def test_drive_time_follows_each_segments_own_speed_not_an_average() -> None:
    line = route_through(EQUATOR, mph=[30.0, 60.0])
    slow_half = DEGREE_MILES / 30 * 3600

    assert line.time_at(DEGREE_MILES / 2) == pytest.approx(slow_half / 2, rel=1e-4)
    assert line.time_at(DEGREE_MILES * 1.5) == pytest.approx(slow_half * 1.25, rel=1e-4)


@pytest.mark.parametrize("seconds", [-1.0, 0.0])
def test_mile_at_the_start_is_zero(seconds: float) -> None:
    assert route_through(EQUATOR).mile_at(seconds) == 0.0


def test_mile_at_the_travel_time_or_later_is_the_destination() -> None:
    line = route_through(EQUATOR)

    assert line.mile_at(line.travel_time_s) == line.length_miles
    assert line.mile_at(line.travel_time_s + 600) == line.length_miles
    assert line.time_at(line.length_miles + 1) == line.travel_time_s
    assert line.time_at(-1.0) == 0.0


def test_time_and_mile_round_trip_on_a_road_like_route() -> None:
    route = road_like_route(length_miles=60.0, count=900)
    line = measure_route(route.points, route.times_s)

    for mile in (0.0, 0.37, 5.0, 17.25, 33.3, 59.0, line.length_miles):
        assert line.mile_at(line.time_at(mile)) == pytest.approx(mile, abs=1e-9)


def test_repeated_points_do_not_divide_by_zero() -> None:
    a, b = LatLon(0.0, 0.0), LatLon(0.0, 1.0)
    line = measure_route([a, b, b, LatLon(0.0, 2.0)], [0.0, 60.0, 90.0, 120.0])

    assert line.point_at(DEGREE_MILES) == b
    assert line.time_at(DEGREE_MILES) == 90.0
    assert line.mile_at(75.0) == pytest.approx(DEGREE_MILES)


def test_repeated_times_keep_mile_at_rising() -> None:
    line = measure_route([*EQUATOR, LatLon(0.0, 3.0)], [0.0, 60.0, 60.0, 120.0])

    miles = [line.mile_at(s) for s in (59.9, 60.0, 60.1)]

    assert miles == sorted(miles)
    assert miles[1] == pytest.approx(2 * DEGREE_MILES)


def test_points_along_matches_point_at_in_one_walk() -> None:
    route = road_like_route(length_miles=40.0, count=600)
    line = measure_route(route.points, route.times_s)
    marks = [-1.0, 0.0, 0.05, 3.3, 3.3, 12.0, 39.99, line.length_miles, 50.0]

    assert points_along(line, marks) == [line.point_at(mile) for mile in marks]


def test_points_along_refuses_miles_that_go_back() -> None:
    with pytest.raises(ValueError, match="must not decrease"):
        points_along(route_through(EQUATOR), [10.0, 5.0])


@pytest.mark.parametrize(
    ("length", "every", "expected"),
    [
        (10.0, 3.0, [0.0, 3.0, 6.0, 9.0, 10.0]),
        (9.0, 3.0, [0.0, 3.0, 6.0, 9.0]),
        (2.0, 3.0, [0.0, 2.0]),
    ],
    ids=["remainder", "exact-multiple", "shorter-than-step"],
)
def test_even_marks_end_at_the_length_without_a_duplicate(
    length: float, every: float, expected: list[float]
) -> None:
    assert even_marks(length, every) == expected


def test_even_marks_needs_a_positive_step() -> None:
    with pytest.raises(ValueError, match="positive"):
        even_marks(10.0, 0.0)


@pytest.mark.parametrize(
    ("to", "bearing"),
    [
        (LatLon(1.0, 0.0), 0.0),
        (LatLon(0.0, 1.0), 90.0),
        (LatLon(-1.0, 0.0), 180.0),
        (LatLon(0.0, -1.0), 270.0),
    ],
    ids=["north", "east", "south", "west"],
)
def test_initial_bearing_is_clockwise_from_north(to: LatLon, bearing: float) -> None:
    assert initial_bearing_deg(LatLon(0.0, 0.0), to) == pytest.approx(bearing, abs=1e-9)


@pytest.mark.parametrize("bearing", [0.0, 45.0, 135.0, 260.0])
def test_destination_point_travels_the_distance_on_the_bearing(bearing: float) -> None:
    start = LatLon(39.78, -89.65)

    end = destination_point(start, bearing_deg=bearing, miles=120.0)

    assert haversine_miles(start, end) == pytest.approx(120.0, abs=1e-6)
    assert initial_bearing_deg(start, end) == pytest.approx(bearing, abs=1e-6)


def test_destination_point_wraps_longitude_at_the_antimeridian() -> None:
    end = destination_point(LatLon(0.0, 179.9), bearing_deg=90.0, miles=DEGREE_MILES * 0.2)

    assert end.lon == pytest.approx(-179.9, abs=1e-9)


def test_straight_helper_spaces_points_evenly() -> None:
    points = straight_points(miles=100.0, count=5)

    gaps = [haversine_miles(a, b) for a, b in itertools.pairwise(points)]
    assert gaps == pytest.approx([25.0] * 4, abs=1e-9)
