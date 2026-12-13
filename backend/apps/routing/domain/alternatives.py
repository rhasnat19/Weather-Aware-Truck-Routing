import math
from collections import defaultdict
from collections.abc import Sequence

from apps.routing.domain.geometry import (
    MERCATOR_MAX_LAT,
    MILES_PER_DEGREE,
    LatLon,
    RouteLine,
    destination_point,
    even_marks,
    initial_bearing_deg,
    points_along,
)
from apps.routing.domain.plan import MAX_ROUTES

# A fifth of the route's length to the side: far enough that the router must take other roads.
VIA_OFFSET_FRACTION = 0.2
# The heading at the middle runs from 40% to 60% of the length, so one bend cannot set it.
HEADING_FROM_FRACTION = 0.4
HEADING_TO_FRACTION = 0.6
# Routes within 0.1 mi (161 m) share a road: opposite carriageways and map drift fit inside it.
OVERLAP_TOLERANCE_MILES = 0.1
# Overlap is counted in pieces of at most 0.1 mi, the resolution of the risk miles in a reply.
OVERLAP_PIECE_MILES = 0.1
# A detour sharing 80% or more of its road with a kept route meets much the same weather.
MAX_OVERLAP_FRACTION = 0.8
# A detour taking over half as long again as the fastest is too costly a way round the weather.
MAX_TIME_RATIO = 1.5

type GridKey = tuple[int, int]


def via_points(
    line: RouteLine, *, offset_fraction: float = VIA_OFFSET_FRACTION
) -> tuple[LatLon, LatLon]:
    """Left and right points square to the route's middle, offset_fraction of its length away."""
    length = line.length_miles
    marks = [HEADING_FROM_FRACTION * length, 0.5 * length, HEADING_TO_FRACTION * length]
    before, middle, after = points_along(line, marks)
    heading = initial_bearing_deg(before, after)
    offset = offset_fraction * length
    return (
        destination_point(middle, bearing_deg=heading - 90, miles=offset),
        destination_point(middle, bearing_deg=heading + 90, miles=offset),
    )


def overlap_fraction(
    candidate: RouteLine, other: RouteLine, *, tolerance_miles: float = OVERLAP_TOLERANCE_MILES
) -> float:
    """Share of the candidate's length that runs within tolerance_miles of the other route."""
    max_lat = min(MERCATOR_MAX_LAT, max(abs(p.lat) for p in (*candidate.points, *other.points)))
    lat_cell = tolerance_miles / MILES_PER_DEGREE
    lon_cell = lat_cell / math.cos(math.radians(max_lat))
    grid: defaultdict[GridKey, list[LatLon]] = defaultdict(list)
    # Points on the other route at half the tolerance, bucketed so each lookup is local.
    for point in points_along(other, even_marks(other.length_miles, tolerance_miles / 2)):
        grid[(math.floor(point.lat / lat_cell), math.floor(point.lon / lon_cell))].append(point)

    pieces = max(1, math.ceil(candidate.length_miles / OVERLAP_PIECE_MILES))
    piece = candidate.length_miles / pieces
    centres = points_along(candidate, [(k + 0.5) * piece for k in range(pieces)])
    shared = sum(1 for point in centres if _near(point, grid, lat_cell, lon_cell, tolerance_miles))
    return shared / pieces


def _near(
    point: LatLon,
    grid: defaultdict[GridKey, list[LatLon]],
    lat_cell: float,
    lon_cell: float,
    tolerance_miles: float,
) -> bool:
    row, col = math.floor(point.lat / lat_cell), math.floor(point.lon / lon_cell)
    x_scale = MILES_PER_DEGREE * math.cos(math.radians(point.lat))
    return any(
        math.hypot((other.lat - point.lat) * MILES_PER_DEGREE, (other.lon - point.lon) * x_scale)
        <= tolerance_miles
        for d_row in (-1, 0, 1)
        for d_col in (-1, 0, 1)
        for other in grid.get((row + d_row, col + d_col), ())
    )


def select_alternatives(
    *, routes: Sequence[RouteLine], candidates: Sequence[RouteLine], max_routes: int = MAX_ROUTES
) -> tuple[int, ...]:
    """Candidates kept, by index: overlap with each kept route < 80%, time <= 1.5x the fastest."""
    if not routes:
        raise ValueError("alternatives are judged against at least one route")
    fastest = min(route.travel_time_s for route in routes)
    kept = list(routes)
    chosen: list[int] = []
    for index, candidate in enumerate(candidates):
        if len(kept) >= max_routes:
            break
        if candidate.travel_time_s > MAX_TIME_RATIO * fastest:
            continue
        if any(overlap_fraction(candidate, route) >= MAX_OVERLAP_FRACTION for route in kept):
            continue
        kept.append(candidate)
        chosen.append(index)
    return tuple(chosen)
