"""Synthetic routes: seeded road-like wiggly ones for timing, and plain lines for exact checks."""

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

from apps.routing.domain.geometry import (
    METRES_PER_MILE,
    MILES_PER_DEGREE,
    LatLon,
    RouteLine,
    destination_point,
    haversine_miles,
    measure_route,
)

# Lateral wiggles (amplitude m, wavelength m): bends of 100-300 m, as real roads have.
WIGGLES = ((100.0, 1_200.0), (200.0, 3_500.0), (300.0, 9_000.0))
JITTER_M = 5.0
MEANDER_DEG, MEANDER_MILES = 25.0, 300.0
DALLAS = LatLon(32.7767, -96.797)
PLAINS = LatLon(40.0, -100.0)


@dataclass(frozen=True, slots=True)
class SyntheticRoute:
    points: tuple[LatLon, ...]
    times_s: tuple[float, ...]


def _generate(
    *, start: LatLon, bearing_deg: float, base_miles: float, count: int, seed: int
) -> SyntheticRoute:
    rng = random.Random(seed)
    phases = [rng.uniform(0, 2 * math.pi) for _ in range(len(WIGGLES) + 2)]
    step = base_miles / (count - 1)
    lat, lon = start.lat, start.lon
    points: list[LatLon] = []
    for i in range(count):
        s = i * step
        heading = math.radians(
            bearing_deg + MEANDER_DEG * math.sin(2 * math.pi * s / MEANDER_MILES + phases[0])
        )
        s_m = s * METRES_PER_MILE
        offset_m = sum(
            amplitude * math.sin(2 * math.pi * s_m / wavelength + phase)
            for (amplitude, wavelength), phase in zip(WIGGLES, phases[1:], strict=False)
        ) + rng.gauss(0, JITTER_M)
        offset = offset_m / METRES_PER_MILE
        cos_lat = math.cos(math.radians(lat))
        side = heading + math.pi / 2
        points.append(
            LatLon(
                lat + offset * math.cos(side) / MILES_PER_DEGREE,
                lon + offset * math.sin(side) / (MILES_PER_DEGREE * cos_lat),
            )
        )
        lat += step * math.cos(heading) / MILES_PER_DEGREE
        lon += step * math.sin(heading) / (MILES_PER_DEGREE * cos_lat)

    # Speeds vary along the way; times are whole seconds, as the routing provider reports them.
    times = [0.0]
    elapsed = 0.0
    walked = 0.0
    for a, b in pairwise(points):
        segment = haversine_miles(a, b)
        walked += segment
        mph = 62 + 8 * math.sin(2 * math.pi * walked / 90 + phases[-1])
        elapsed += segment / mph * 3600
        times.append(float(round(elapsed)))
    return SyntheticRoute(tuple(points), tuple(times))


def road_like_route(
    *,
    start: LatLon = DALLAS,
    bearing_deg: float = 20.0,
    length_miles: float = 1_000.0,
    count: int = 15_000,
    seed: int = 7,
) -> SyntheticRoute:
    """About length_miles of wiggly road in count points, with integer per-point drive times."""
    draft = _generate(
        start=start, bearing_deg=bearing_deg, base_miles=length_miles, count=count, seed=seed
    )
    walked = sum(haversine_miles(a, b) for a, b in pairwise(draft.points))
    return _generate(
        start=start,
        bearing_deg=bearing_deg,
        base_miles=length_miles * length_miles / walked,
        count=count,
        seed=seed,
    )


def route_through(points: Sequence[LatLon], *, mph: float | Sequence[float] = 60.0) -> RouteLine:
    """A measured route through the points at a steady speed, or one speed per segment."""
    speeds = [mph] * (len(points) - 1) if isinstance(mph, float | int) else list(mph)
    times = [0.0]
    for (a, b), speed in zip(pairwise(points), speeds, strict=True):
        times.append(times[-1] + haversine_miles(a, b) / speed * 3600)
    return measure_route(points, times)


def straight_points(
    *, start: LatLon = PLAINS, bearing_deg: float = 0.0, miles: float, count: int
) -> list[LatLon]:
    """count evenly spaced points on a great circle, miles long."""
    return [
        destination_point(start, bearing_deg=bearing_deg, miles=miles * i / (count - 1))
        for i in range(count)
    ]


def exact_line(
    miles: Sequence[float], times_s: Sequence[float], *, start: LatLon = PLAINS
) -> RouteLine:
    """A route due north with exactly these cumulative miles and drive seconds at its vertices."""
    points = tuple(destination_point(start, bearing_deg=0.0, miles=mile) for mile in miles)
    return RouteLine(points=points, miles=tuple(miles), times_s=tuple(times_s))


# Latitude 37.505 snaps up to 37.51 and anything just below it down to 37.50.
SNAP_LINE_LAT = 37.505


def ends_just_past_a_mark(*, lon: float = -95.99) -> list[LatLon]:
    """100.08 mi due north, the last mark and destination either side of a snap line."""
    # At a 10 or 25 mi interval the destination then stands for the last 0.04 mi.
    start = LatLon(SNAP_LINE_LAT - 100.04 / MILES_PER_DEGREE, lon)
    return straight_points(start=start, miles=100.08, count=40)
