import pytest

from apps.routing.domain.alternatives import (
    MAX_OVERLAP_FRACTION,
    MAX_TIME_RATIO,
    overlap_fraction,
    select_alternatives,
    via_points,
)
from apps.routing.domain.geometry import (
    LatLon,
    RouteLine,
    destination_point,
    haversine_miles,
    initial_bearing_deg,
    measure_route,
)
from apps.routing.tests.domain.synthetic import route_through, straight_points

START = LatLon(38.0, -95.0)
HOUR = 3_600


def timed(points: list[LatLon], travel_time_s: int) -> RouteLine:
    shape = route_through(points)
    return measure_route(points, [t * travel_time_s / shape.travel_time_s for t in shape.times_s])


def north_100(travel_time_s: int = 2 * HOUR) -> RouteLine:
    return timed(straight_points(start=START, miles=100.0, count=1_001), travel_time_s)


def shared_then_east(shared_miles: float, *, travel_time_s: int = 2 * HOUR) -> RouteLine:
    """Follows north_100 for shared_miles, then turns east for the rest of 100 miles."""
    shared = straight_points(start=START, miles=shared_miles, count=int(shared_miles * 10) + 1)
    turn = shared[-1]
    away = straight_points(
        start=turn, bearing_deg=90.0, miles=100.0 - shared_miles, count=int(100 - shared_miles) + 1
    )
    return timed(shared + away[1:], travel_time_s)


def east_of_north_100(miles: float, *, travel_time_s: int = 2 * HOUR) -> RouteLine:
    start = destination_point(START, bearing_deg=90.0, miles=miles)
    return timed(straight_points(start=start, miles=100.0, count=1_001), travel_time_s)


def test_via_points_sit_either_side_of_the_middle_at_a_fifth_of_the_length() -> None:
    line = north_100()
    middle = line.point_at(50.0)

    left, right = via_points(line)

    assert haversine_miles(middle, left) == pytest.approx(20.0, rel=1e-3)
    assert haversine_miles(middle, right) == pytest.approx(20.0, rel=1e-3)
    assert initial_bearing_deg(middle, left) == pytest.approx(270.0, abs=0.1)
    assert initial_bearing_deg(middle, right) == pytest.approx(90.0, abs=0.1)


def tightening_curve(miles: int = 100) -> RouteLine:
    """Turns ever more sharply, so each stretch of it has its own heading."""
    points = [START]
    for half_mile in range(2 * miles):
        progress = half_mile / (2 * miles)
        bearing = 180.0 * progress**2
        points.append(destination_point(points[-1], bearing_deg=bearing, miles=0.5))
    return timed(points, 2 * HOUR)


def test_via_points_take_the_heading_from_40_to_60_percent_of_the_route() -> None:
    line = tightening_curve()
    length = line.length_miles
    middle = line.point_at(0.5 * length)

    def heading(start: float, end: float) -> float:
        return initial_bearing_deg(line.point_at(start * length), line.point_at(end * length))

    left, right = via_points(line)

    # The other stretches turn the heading by tenths of a degree or more.
    assert abs(heading(0.4, 0.6) - heading(0.45, 0.55)) > 0.1
    assert abs(heading(0.4, 0.6) - heading(0.3, 0.7)) > 0.5
    expected = heading(0.4, 0.6)
    offset = 0.2 * length
    want_left = destination_point(middle, bearing_deg=expected - 90, miles=offset)
    want_right = destination_point(middle, bearing_deg=expected + 90, miles=offset)
    assert (left.lat, left.lon) == pytest.approx((want_left.lat, want_left.lon), abs=1e-9)
    assert (right.lat, right.lon) == pytest.approx((want_right.lat, want_right.lon), abs=1e-9)


def test_via_point_offset_can_be_tuned() -> None:
    line = north_100()

    left, _ = via_points(line, offset_fraction=0.1)

    assert haversine_miles(line.point_at(50.0), left) == pytest.approx(10.0, rel=1e-3)


@pytest.mark.parametrize(
    ("candidate", "expected"),
    [
        (north_100(), 1.0),
        (east_of_north_100(5.0), 0.0),
        (east_of_north_100(0.05), 1.0),
        (east_of_north_100(0.2), 0.0),
    ],
    ids=["identical", "five-miles-away", "within-tolerance", "beyond-tolerance"],
)
def test_overlap_of_whole_routes(candidate: RouteLine, expected: float) -> None:
    assert overlap_fraction(candidate, north_100()) == expected


def test_overlap_is_measured_by_miles_not_points() -> None:
    dense_shared = straight_points(start=START, miles=50.0, count=2_001)
    sparse_away = [destination_point(dense_shared[-1], bearing_deg=90.0, miles=50.0)]
    candidate = route_through(dense_shared + sparse_away)

    assert overlap_fraction(candidate, north_100()) == pytest.approx(0.5, abs=0.01)


@pytest.mark.parametrize(
    ("shared_miles", "kept"),
    [(30.0, True), (78.0, True), (82.0, False), (95.0, False)],
    ids=lambda v: str(v),
)
def test_a_candidate_must_overlap_a_kept_route_by_less_than_80_percent(
    shared_miles: float, kept: bool
) -> None:
    chosen = select_alternatives(routes=[north_100()], candidates=[shared_then_east(shared_miles)])

    assert chosen == ((0,) if kept else ())


def test_a_candidate_overlapping_exactly_80_percent_is_rejected() -> None:
    # Five 0.09-mile pieces: three on the route, one within 0.1 mi past the turn, one beyond.
    turn = destination_point(START, bearing_deg=0.0, miles=0.27)
    candidate = timed([START, turn, destination_point(turn, bearing_deg=90.0, miles=0.18)], 30)
    assert overlap_fraction(candidate, north_100()) == MAX_OVERLAP_FRACTION

    chosen = select_alternatives(routes=[north_100()], candidates=[candidate])

    assert chosen == ()


@pytest.mark.parametrize(
    ("travel_time_s", "kept"),
    [(int(MAX_TIME_RATIO * 2 * HOUR), True), (int(MAX_TIME_RATIO * 2 * HOUR) + 1, False)],
    ids=["exactly-1.5x", "just-over-1.5x"],
)
def test_a_candidate_may_take_at_most_one_and_a_half_times_the_fastest(
    travel_time_s: int, kept: bool
) -> None:
    candidate = east_of_north_100(10.0, travel_time_s=travel_time_s)

    chosen = select_alternatives(routes=[north_100()], candidates=[candidate])

    assert chosen == ((0,) if kept else ())


def test_a_second_candidate_is_also_judged_against_the_first_one_kept() -> None:
    first = east_of_north_100(10.0)
    copy_of_first = east_of_north_100(10.0)

    chosen = select_alternatives(routes=[north_100()], candidates=[first, copy_of_first])

    assert chosen == (0,)


def test_candidates_stop_once_three_routes_are_kept() -> None:
    routes = [north_100(), east_of_north_100(10.0)]

    chosen = select_alternatives(
        routes=routes, candidates=[east_of_north_100(20.0), east_of_north_100(30.0)]
    )

    assert chosen == (0,)


def test_alternatives_are_judged_against_at_least_one_route() -> None:
    with pytest.raises(ValueError, match="at least one route"):
        select_alternatives(routes=[], candidates=[north_100()])
