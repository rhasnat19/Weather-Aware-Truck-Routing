import math
from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

# Mean Earth radius (IUGG, 6,371.0088 km) in statute miles.
EARTH_RADIUS_MILES = 3958.7613
METRES_PER_MILE = 1609.344
EARTH_RADIUS_METRES = EARTH_RADIUS_MILES * METRES_PER_MILE
MILES_PER_DEGREE = math.pi * EARTH_RADIUS_MILES / 180
SIMPLIFY_TOLERANCE_METRES = 50.0
# Web Mercator's latitude limit; the map cannot draw beyond it.
MERCATOR_MAX_LAT = 85.05112878

type LonLat = tuple[float, float]


@dataclass(frozen=True, slots=True)
class LatLon:
    lat: float
    lon: float


def haversine_miles(a: LatLon, b: LatLon) -> float:
    """Great-circle distance between two WGS84 points, in miles."""
    lat1, lat2 = math.radians(a.lat), math.radians(b.lat)
    d_lat = lat2 - lat1
    d_lon = math.radians(b.lon - a.lon)
    h = math.sin(d_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(d_lon / 2) ** 2
    # Rounding can push h a hair above 1 for antipodal points.
    return 2 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(h)))


def initial_bearing_deg(a: LatLon, b: LatLon) -> float:
    """Initial great-circle bearing from a to b, degrees clockwise from north in [0, 360)."""
    lat1, lat2 = math.radians(a.lat), math.radians(b.lat)
    d_lon = math.radians(b.lon - a.lon)
    y = math.sin(d_lon) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(d_lon)
    return math.degrees(math.atan2(y, x)) % 360


def destination_point(origin: LatLon, *, bearing_deg: float, miles: float) -> LatLon:
    """The point reached by travelling a great-circle distance from origin on a bearing."""
    lat1, lon1 = math.radians(origin.lat), math.radians(origin.lon)
    theta, delta = math.radians(bearing_deg), miles / EARTH_RADIUS_MILES
    sin_lat2 = math.sin(lat1) * math.cos(delta) + math.cos(lat1) * math.sin(delta) * math.cos(theta)
    lat2 = math.asin(max(-1.0, min(1.0, sin_lat2)))
    lon2 = lon1 + math.atan2(
        math.sin(theta) * math.sin(delta) * math.cos(lat1),
        math.cos(delta) - math.sin(lat1) * sin_lat2,
    )
    return LatLon(math.degrees(lat2), (math.degrees(lon2) + 540) % 360 - 180)


@dataclass(frozen=True, slots=True)
class RouteLine:
    """A route walked once by measure_route: cumulative miles and drive seconds per point."""

    points: tuple[LatLon, ...]
    miles: tuple[float, ...]
    times_s: tuple[float, ...]

    @property
    def length_miles(self) -> float:
        return self.miles[-1]

    @property
    def travel_time_s(self) -> int:
        return int(self.times_s[-1])

    def point_at(self, mile: float) -> LatLon:
        """Position at a distance along the route, interpolated inside its segment."""
        if mile >= self.miles[-1]:
            return self.points[-1]
        if mile <= 0:
            return self.points[0]
        i, t = _segment(self.miles, mile)
        a, b = self.points[i], self.points[i + 1]
        return LatLon(a.lat + t * (b.lat - a.lat), a.lon + t * (b.lon - a.lon))

    def time_at(self, mile: float) -> float:
        """Provider drive time to a distance along the route, in seconds."""
        if mile >= self.miles[-1]:
            return self.times_s[-1]
        if mile <= 0:
            return 0.0
        i, t = _segment(self.miles, mile)
        return self.times_s[i] + t * (self.times_s[i + 1] - self.times_s[i])

    def mile_at(self, seconds: float) -> float:
        """Distance along the route after driving for some seconds, from the provider's times."""
        if seconds >= self.times_s[-1]:
            return self.miles[-1]
        if seconds <= 0:
            return 0.0
        i, t = _segment(self.times_s, seconds)
        return self.miles[i] + t * (self.miles[i + 1] - self.miles[i])


def even_marks(length_miles: float, every_miles: float) -> list[float]:
    """Miles 0, every_miles, twice that, and so on below length_miles, then length_miles."""
    if every_miles <= 0:
        raise ValueError("every_miles must be positive")
    marks: list[float] = []
    k = 0
    while k * every_miles < length_miles:
        marks.append(k * every_miles)
        k += 1
    marks.append(length_miles)
    return marks


def points_along(line: RouteLine, miles: Sequence[float]) -> list[LatLon]:
    """Positions at ascending miles along the route, found in one forward walk."""
    found: list[LatLon] = []
    i = 0
    previous = -math.inf
    for mile in miles:
        if mile < previous:
            raise ValueError("miles must not decrease")
        previous = mile
        if mile >= line.miles[-1]:
            found.append(line.points[-1])
        elif mile <= 0:
            found.append(line.points[0])
        else:
            while line.miles[i + 1] <= mile:
                i += 1
            t = (mile - line.miles[i]) / (line.miles[i + 1] - line.miles[i])
            a, b = line.points[i], line.points[i + 1]
            found.append(LatLon(a.lat + t * (b.lat - a.lat), a.lon + t * (b.lon - a.lon)))
    return found


def _segment(stops: Sequence[float], value: float) -> tuple[int, float]:
    # Callers pass stops[0] <= value < stops[-1], so stops[i] <= value < stops[i + 1].
    i = bisect_right(stops, value) - 1
    return i, (value - stops[i]) / (stops[i + 1] - stops[i])


def measure_route(points: Sequence[LatLon], times_s: Sequence[float]) -> RouteLine:
    """One haversine walk over the provider's points, with its cumulative times from 0."""
    if len(points) < 2:
        raise ValueError("a route needs at least two points")
    if len(times_s) != len(points):
        raise ValueError("times_s needs one entry per point")
    if times_s[0] != 0:
        raise ValueError("times_s must start at 0")
    if not all(math.isfinite(t) for t in times_s) or any(b < a for a, b in pairwise(times_s)):
        raise ValueError("times_s must be finite and never decrease")
    total_s = times_s[-1]
    travel_time_s = round(total_s)
    if travel_time_s <= 0:
        raise ValueError("a route needs a travel time of at least one second")

    lats = [math.radians(p.lat) for p in points]
    lons = [math.radians(p.lon) for p in points]
    cos_lats = [math.cos(lat) for lat in lats]
    miles = [0.0]
    total = 0.0
    for i in range(1, len(points)):
        h = (
            math.sin((lats[i] - lats[i - 1]) / 2) ** 2
            + cos_lats[i - 1] * cos_lats[i] * math.sin((lons[i] - lons[i - 1]) / 2) ** 2
        )
        total += 2 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(h)))
        miles.append(total)
    if total <= 0:
        raise ValueError("a route needs a positive length")

    # Scale so the last time is the whole-second travel time the API reports.
    scale = travel_time_s / total_s
    times = [min(t * scale, travel_time_s) for t in times_s[:-1]]
    times.append(float(travel_time_s))
    return RouteLine(points=tuple(points), miles=tuple(miles), times_s=tuple(times))


def simplify_indices(
    points: Sequence[LatLon], *, tolerance_m: float = SIMPLIFY_TOLERANCE_METRES
) -> tuple[int, ...]:
    """Douglas-Peucker keepers within tolerance_m, measured in Web Mercator as the map draws."""
    n = len(points)
    if n <= 2:
        return tuple(range(n))
    lats = [math.radians(max(-MERCATOR_MAX_LAT, min(MERCATOR_MAX_LAT, p.lat))) for p in points]
    xs = [math.radians(p.lon) for p in points]
    ys = [math.log(math.tan(math.pi / 4 + lat / 2)) for lat in lats]
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        first, last = stack.pop()
        if last - first < 2:
            continue
        tolerance = tolerance_m / (EARTH_RADIUS_METRES * math.cos((lats[first] + lats[last]) / 2))
        split = _farthest_beyond(xs, ys, first, last, tolerance)
        if split is not None:
            keep[split] = True
            stack.append((first, split))
            stack.append((split, last))
    return tuple(i for i, kept in enumerate(keep) if kept)


def _farthest_beyond(
    xs: Sequence[float], ys: Sequence[float], first: int, last: int, tolerance: float
) -> int | None:
    """Index of the point farthest from the chord first-last if it is beyond tolerance."""
    ax, ay, bx, by = xs[first], ys[first], xs[last], ys[last]
    dx, dy = bx - ax, by - ay
    inner = list(zip(xs[first + 1 : last], ys[first + 1 : last], strict=True))
    length = math.hypot(dx, dy)
    if length == 0:
        distances = [math.hypot(x - ax, y - ay) for x, y in inner]
    else:
        # Distance to the infinite line is cheap and never more than the distance to the chord.
        distances = [abs((x - ax) * dy - (y - ay) * dx) / length for x, y in inner]
        if max(distances) <= tolerance:
            distances = [_overshoot(x, y, ax, ay, bx, by) for x, y in inner]
    worst = max(distances)
    return first + 1 + distances.index(worst) if worst > tolerance else None


def _overshoot(x: float, y: float, ax: float, ay: float, bx: float, by: float) -> float:
    """How far a point projects past either end of the chord a-b; 0 when it projects inside."""
    if (x - ax) * (bx - ax) + (y - ay) * (by - ay) < 0:
        return math.hypot(x - ax, y - ay)
    if (x - bx) * (ax - bx) + (y - by) * (ay - by) < 0:
        return math.hypot(x - bx, y - by)
    return 0.0


@dataclass(frozen=True, slots=True)
class RouteGeometry:
    """The response line and, per span, its inclusive start and end index into that line."""

    coordinates: tuple[LonLat, ...]
    spans: tuple[tuple[int, int], ...]


def route_geometry(
    line: RouteLine,
    *,
    span_boundaries: Sequence[float],
    tolerance_m: float = SIMPLIFY_TOLERANCE_METRES,
) -> RouteGeometry:
    """The simplified line with each span boundary as a vertex, and each span's index pair."""
    if any(b <= a for a, b in pairwise(span_boundaries)) or any(
        not 0 < b < line.length_miles for b in span_boundaries
    ):
        raise ValueError("span boundaries must rise strictly and lie inside the route")
    kept = simplify_indices(line.points, tolerance_m=tolerance_m)
    coordinates: list[LonLat] = []
    marks: list[int] = []
    pending = 0
    for start, end in pairwise(kept):
        vertex = line.points[start]
        coordinates.append((vertex.lon, vertex.lat))
        while pending < len(span_boundaries) and span_boundaries[pending] < line.miles[end]:
            boundary = span_boundaries[pending]
            if boundary != line.miles[start]:
                point = line.point_at(boundary)
                coordinates.append((point.lon, point.lat))
            marks.append(len(coordinates) - 1)
            pending += 1
    final = line.points[kept[-1]]
    coordinates.append((final.lon, final.lat))
    starts = (0, *marks)
    ends = (*marks, len(coordinates) - 1)
    return RouteGeometry(tuple(coordinates), tuple(zip(starts, ends, strict=True)))
