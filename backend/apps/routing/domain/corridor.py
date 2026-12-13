import math
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

from apps.routing.domain.geometry import (
    MERCATOR_MAX_LAT,
    MILES_PER_DEGREE,
    LatLon,
    RouteLine,
    even_marks,
    points_along,
)
from apps.routing.domain.plan import MAX_HEAT_CELLS, SLIDER_HOURS, HeatCell, Heatmap
from apps.routing.domain.risk import RiskLevel, WeatherSample, classify_sample

# Every coarser step is a whole multiple of the base, so its cells are a subset of the base lattice.
BASE_STEP_DEG = 0.25
CELL_STEPS_DEG = (0.25, 0.5, 0.75, 1.0)
# Weather under 50 mi from a route is near enough to bear on the trip; the rest is left off.
CORRIDOR_MILES = 50.0
# Full strength out to 30 mi, then fading, so the corridor's edge reads as context.
FULL_STRENGTH_MILES = 30.0
# A cell inside the corridor never rounds down to fully transparent.
MIN_FADE = 0.01
# Every cell near each chord is measured; chords this long keep distances within 1 mi of true.
SAMPLE_EVERY_MILES = 2.0

type LatticeIndex = tuple[int, int]


@dataclass(frozen=True, slots=True)
class CorridorCell:
    lat: float
    lon: float
    distance_miles: float
    fade: float


@dataclass(frozen=True, slots=True)
class Corridor:
    step_deg: float
    cells: tuple[CorridorCell, ...]


def fade_at(distance_miles: float) -> float:
    """1 within 30 miles of a route, then falling towards the 50-mile edge without reaching 0."""
    if distance_miles <= FULL_STRENGTH_MILES:
        return 1.0
    edge = CORRIDOR_MILES - FULL_STRENGTH_MILES
    return max(MIN_FADE, round((CORRIDOR_MILES - distance_miles) / edge, 2))


def corridor_cells(routes: Sequence[RouteLine], *, max_cells: int = MAX_HEAT_CELLS) -> Corridor:
    """Cells within 50 mi of a route on the finest step that fits; if none fits, the nearest."""
    if not routes:
        raise ValueError("a corridor needs at least one route")
    nearest: dict[LatticeIndex, float] = {}
    for line in routes:
        samples = points_along(line, even_marks(line.length_miles, SAMPLE_EVERY_MILES))
        for a, b in pairwise(samples):
            _mark_cells_near(a, b, nearest)

    step = CELL_STEPS_DEG[0]
    chosen: list[tuple[LatticeIndex, float]] = []
    for step in CELL_STEPS_DEG:
        stride = round(step / BASE_STEP_DEG)
        chosen = [
            (index, distance)
            for index, distance in nearest.items()
            if index[0] % stride == 0 and index[1] % stride == 0
        ]
        if len(chosen) <= max_cells:
            break
    else:
        chosen = sorted(chosen, key=lambda item: (item[1], item[0]))[:max_cells]
    cells = sorted(
        (
            CorridorCell(
                lat=row * BASE_STEP_DEG,
                lon=col * BASE_STEP_DEG,
                distance_miles=distance,
                fade=fade_at(distance),
            )
            for (row, col), distance in chosen
        ),
        key=lambda cell: (cell.lat, cell.lon),
    )
    return Corridor(step_deg=step, cells=tuple(cells))


def _mark_cells_near(a: LatLon, b: LatLon, nearest: dict[LatticeIndex, float]) -> None:
    """Record each base-lattice cell's distance to the chord a-b where it is under 50 miles."""
    reach_lat = CORRIDOR_MILES / MILES_PER_DEGREE
    mid_lat = (a.lat + b.lat) / 2
    low_row = math.ceil((min(a.lat, b.lat) - reach_lat) / BASE_STEP_DEG)
    high_row = math.floor((max(a.lat, b.lat) + reach_lat) / BASE_STEP_DEG)
    for row in range(low_row, high_row + 1):
        cell_lat = row * BASE_STEP_DEG
        if abs(cell_lat) > MERCATOR_MAX_LAT:
            continue
        # Local flat approximation, scaled at the latitude between the cell and the chord.
        x_scale = MILES_PER_DEGREE * math.cos(math.radians((cell_lat + mid_lat) / 2))
        ay = (a.lat - cell_lat) * MILES_PER_DEGREE
        by = (b.lat - cell_lat) * MILES_PER_DEGREE
        reach_lon = CORRIDOR_MILES / x_scale
        low_col = math.ceil((min(a.lon, b.lon) - reach_lon) / BASE_STEP_DEG)
        high_col = math.floor((max(a.lon, b.lon) + reach_lon) / BASE_STEP_DEG)
        for col in range(low_col, high_col + 1):
            cell_lon = col * BASE_STEP_DEG
            distance = _distance_to_chord(
                (a.lon - cell_lon) * x_scale, ay, (b.lon - cell_lon) * x_scale, by
            )
            if distance < CORRIDOR_MILES:
                index = (row, col)
                known = nearest.get(index)
                if known is None or distance < known:
                    nearest[index] = distance


def _distance_to_chord(ax: float, ay: float, bx: float, by: float) -> float:
    """Distance from the origin to the segment a-b in a flat frame."""
    dx, dy = bx - ax, by - ay
    length_sq = dx * dx + dy * dy
    t = 0.0 if length_sq == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / length_sq))
    return math.hypot(ax + t * dx, ay + t * dy)


def build_heatmap(
    corridor: Corridor,
    *,
    samples: Sequence[Sequence[WeatherSample | None]],
    load_lb: int,
) -> Heatmap:
    """Classify samples[cell][hour] with the checkpoint rules and load; None is no forecast."""
    if len(samples) != len(corridor.cells) or any(len(hours) != SLIDER_HOURS for hours in samples):
        raise ValueError(f"samples needs {SLIDER_HOURS} hours for every corridor cell")
    levels: list[tuple[RiskLevel | None, ...]] = [
        tuple(
            None if sample is None else classify_sample(sample, load_lb=load_lb).level
            for sample in hours
        )
        for hours in samples
    ]
    # Not the horizon as such: cells whose forecast could not be fetched also end it early.
    available_hours = max(
        (hour + 1 for row in levels for hour, level in enumerate(row) if level is not None),
        default=0,
    )
    cells = tuple(
        HeatCell(lat=cell.lat, lon=cell.lon, fade=cell.fade, levels=row)
        for cell, row in zip(corridor.cells, levels, strict=True)
    )
    return Heatmap(available_hours=available_hours, cell_spacing_deg=corridor.step_deg, cells=cells)
