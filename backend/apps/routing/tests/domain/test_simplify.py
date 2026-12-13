import math
from bisect import bisect_right
from collections.abc import Sequence

import pytest

from apps.routing.domain.geometry import (
    METRES_PER_MILE,
    MILES_PER_DEGREE,
    LatLon,
    RouteLine,
    destination_point,
    measure_route,
    route_geometry,
    simplify_indices,
)
from apps.routing.tests.domain.synthetic import road_like_route, route_through, straight_points

START = LatLon(40.0, -100.0)
METRES_PER_DEGREE = MILES_PER_DEGREE * METRES_PER_MILE


def north(metres: float, east: float = 0.0) -> LatLon:
    """A point some metres north of START, then some metres east (negative is west)."""
    point = destination_point(START, bearing_deg=0.0, miles=metres / METRES_PER_MILE)
    return destination_point(point, bearing_deg=90.0, miles=east / METRES_PER_MILE)


def zigzag(amplitude_m: float, *, corners: int = 8) -> list[LatLon]:
    sides = [0.0, *[amplitude_m * (-1) ** i for i in range(corners)], 0.0]
    return [north(500.0 * i, east) for i, east in enumerate(sides)]


def offset_m(point: LatLon, a: LatLon, b: LatLon) -> float:
    """Distance from point to segment a-b in metres, in a flat frame centred on point."""
    x_scale = METRES_PER_DEGREE * math.cos(math.radians(point.lat))
    ax, ay = (a.lon - point.lon) * x_scale, (a.lat - point.lat) * METRES_PER_DEGREE
    bx, by = (b.lon - point.lon) * x_scale, (b.lat - point.lat) * METRES_PER_DEGREE
    dx, dy = bx - ax, by - ay
    length_sq = dx * dx + dy * dy
    t = 0.0 if length_sq == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / length_sq))
    return math.hypot(ax + t * dx, ay + t * dy)


def worst_offset_m(points: Sequence[LatLon], kept: Sequence[int]) -> float:
    worst = 0.0
    for i, point in enumerate(points):
        after = bisect_right(kept, i)
        if after == len(kept):
            continue
        a, b = points[kept[after - 1]], points[kept[after]]
        worst = max(worst, offset_m(point, a, b))
    return worst


@pytest.mark.parametrize("count", [1, 2], ids=["one-point", "two-points"])
def test_lines_too_short_to_simplify_come_back_whole(count: int) -> None:
    assert simplify_indices([north(100.0 * i) for i in range(count)]) == tuple(range(count))


def test_a_straight_line_keeps_only_its_endpoints() -> None:
    points = straight_points(miles=40.0, count=400)

    assert simplify_indices(points) == (0, 399)


def test_wiggles_under_the_tolerance_are_smoothed_away() -> None:
    assert simplify_indices(zigzag(20.0)) == (0, 9)


def test_wiggles_over_the_tolerance_keep_every_corner() -> None:
    assert simplify_indices(zigzag(100.0)) == tuple(range(10))


def test_an_overshoot_past_the_end_of_the_chord_is_kept() -> None:
    points = [north(0.0), north(1_000.0), north(3_500.0), north(3_000.0)]

    assert simplify_indices(points) == (0, 2, 3)


def test_a_doubling_back_before_the_start_of_the_chord_is_kept() -> None:
    points = [north(0.0), north(-500.0), north(1_000.0), north(3_000.0)]

    assert simplify_indices(points) == (0, 1, 3)


def test_a_closed_loop_keeps_its_far_corners() -> None:
    points = [north(0.0), north(1_000.0), north(1_000.0, 1_000.0), north(0.0, 1_000.0), north(0.0)]

    assert simplify_indices(points) == (0, 1, 2, 3, 4)


@pytest.mark.parametrize(
    "start", [LatLon(32.7767, -96.797), LatLon(60.0, -150.0)], ids=["dallas", "60N"]
)
def test_road_like_route_is_simplified_to_within_50_ground_metres_and_no_finer(
    start: LatLon,
) -> None:
    route = road_like_route(start=start, length_miles=150.0, count=2_250, seed=3)

    kept = simplify_indices(route.points)

    # Without the latitude scaling the worst point would sit near 50 x cos(latitude) metres.
    assert (kept[0], kept[-1]) == (0, len(route.points) - 1)
    assert len(kept) < len(route.points) / 2
    assert 45.0 < worst_offset_m(route.points, kept) <= 50.5


def span_problems(geometry_spans: Sequence[tuple[int, int]], vertex_count: int) -> list[str]:
    problems = []
    if geometry_spans[0][0] != 0 or geometry_spans[-1][1] != vertex_count - 1:
        problems.append("spans must start at 0 and end at the last index")
    problems += [f"span {i} has one point" for i, (a, b) in enumerate(geometry_spans) if b <= a]
    problems += [
        f"spans {i}-{i + 1} do not share a boundary"
        for i in range(len(geometry_spans) - 1)
        if geometry_spans[i][1] != geometry_spans[i + 1][0]
    ]
    return problems


def straight_100_miles() -> RouteLine:
    return route_through(straight_points(start=START, miles=100.0, count=3))


def test_each_span_gets_its_own_vertices_on_a_long_straight_segment() -> None:
    line = straight_100_miles()
    boundaries = [5.0 + 10 * k for k in range(10)]

    geometry = route_geometry(line, span_boundaries=boundaries)

    assert len(geometry.coordinates) == 12
    assert geometry.spans == tuple((i, i + 1) for i in range(11))
    assert span_problems(geometry.spans, len(geometry.coordinates)) == []


def test_inserted_boundary_vertices_sit_on_the_route_at_their_mile() -> None:
    line = straight_100_miles()
    boundaries = [12.5, 37.5, 62.5, 87.5]

    geometry = route_geometry(line, span_boundaries=boundaries)

    for (_, end), mile in zip(geometry.spans, boundaries, strict=False):
        point = line.point_at(mile)
        assert geometry.coordinates[end] == (point.lon, point.lat)


def test_geometry_is_lon_lat_and_runs_from_origin_to_destination() -> None:
    line = straight_100_miles()

    geometry = route_geometry(line, span_boundaries=[50.0])

    assert geometry.coordinates[0] == (line.points[0].lon, line.points[0].lat)
    assert geometry.coordinates[-1] == (line.points[-1].lon, line.points[-1].lat)


def test_a_boundary_on_a_kept_vertex_reuses_it() -> None:
    corner = north(16_093.44)
    line = route_through([north(0.0), corner, destination_point(corner, bearing_deg=90, miles=10)])

    geometry = route_geometry(line, span_boundaries=[line.miles[1]])

    assert len(geometry.coordinates) == 3
    assert geometry.spans == ((0, 1), (1, 2))


def test_a_single_span_covers_the_whole_line() -> None:
    geometry = route_geometry(straight_100_miles(), span_boundaries=[])

    assert geometry.spans == ((0, len(geometry.coordinates) - 1),)


@pytest.mark.parametrize(
    "boundaries",
    [[40.0, 40.0], [60.0, 40.0], [0.0], [100.5], [-1.0]],
    ids=["repeated", "falling", "at-origin", "past-destination", "negative"],
)
def test_span_boundaries_must_rise_inside_the_route(boundaries: list[float]) -> None:
    with pytest.raises(ValueError, match="rise strictly"):
        route_geometry(straight_100_miles(), span_boundaries=boundaries)


def test_spans_stay_sound_on_a_road_like_route() -> None:
    route = road_like_route(length_miles=95.0, count=1_400, seed=5)
    line = measure_route(route.points, route.times_s)
    boundaries = [5.0 + 10 * k for k in range(9)] + [(90.0 + line.length_miles) / 2]

    geometry = route_geometry(line, span_boundaries=boundaries)

    assert len(geometry.spans) == len(boundaries) + 1
    assert span_problems(geometry.spans, len(geometry.coordinates)) == []
