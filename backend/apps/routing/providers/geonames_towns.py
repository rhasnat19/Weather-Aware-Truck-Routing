# Source, downloaded 2026-12-13 (CC BY 4.0; see data/README.md): https://download.geonames.org/export/dump/
"""Bundled US, Canada and Mexico towns with a coarse grid for nearest and radius lookups."""

import functools
import math
from collections.abc import Iterator, Sequence
from pathlib import Path

from apps.routing.domain.geometry import EARTH_RADIUS_MILES, LatLon, haversine_miles
from apps.routing.domain.plan import Attribution
from apps.routing.providers.base import Town

TOWNS_FILE = Path(__file__).resolve().parent.parent / "data" / "towns.tsv"
TOWNS_HEADER = "name\tregion\tlat\tlon\tpopulation"
GEONAMES_ATTRIBUTION = Attribution(
    label="Town names from GeoNames (CC BY 4.0)", url="https://www.geonames.org/"
)
CELL_DEGREES = 0.5


class GeoNamesTownIndex:
    """Grid of CELL_DEGREES squares; a lookup scans only the cells its radius can reach."""

    def __init__(self, towns: Sequence[Town], *, cell_degrees: float = CELL_DEGREES) -> None:
        self._cell = cell_degrees
        self._columns = round(360 / cell_degrees)
        self._rows = round(180 / cell_degrees)
        self._grid: dict[tuple[int, int], list[Town]] = {}
        for town in towns:
            key = (self._row(town.position.lat), self._column(town.position.lon))
            self._grid.setdefault(key, []).append(town)

    def nearest(self, *, position: LatLon, within_miles: float) -> tuple[Town, float] | None:
        found = self.within(position=position, miles=within_miles)
        return found[0] if found else None

    def within(self, *, position: LatLon, miles: float) -> tuple[tuple[Town, float], ...]:
        if not (-90 <= position.lat <= 90 and -180 <= position.lon <= 180):
            raise ValueError("position must be finite and in range")
        if not 0 <= miles < math.inf:
            raise ValueError("radius must be finite and not negative")
        found = [
            (town, distance)
            for town in self._candidates(position, miles)
            if (distance := haversine_miles(position, town.position)) <= miles
        ]
        # Nearest first; ties go to the larger town, then by name, so results are stable.
        found.sort(key=lambda item: (item[1], -item[0].population, item[0].name, item[0].region))
        return tuple(found)

    def _candidates(self, position: LatLon, miles: float) -> Iterator[Town]:
        for key in self._cells(position, miles):
            yield from self._grid.get(key, ())

    def _cells(self, position: LatLon, miles: float) -> Iterator[tuple[int, int]]:
        # Bounding box of a spherical cap (Matuschek), widened by a hair for rounding.
        angle = miles / EARTH_RADIUS_MILES + 1e-9
        south = max(-90.0, position.lat - math.degrees(angle))
        north = min(90.0, position.lat + math.degrees(angle))
        rows = range(self._row(south), self._row(north) + 1)
        lat = math.radians(position.lat)
        if south <= -90 or north >= 90 or math.sin(angle) >= math.cos(lat):
            columns: Sequence[int] = range(self._columns)
        else:
            reach = math.degrees(math.asin(math.sin(angle) / math.cos(lat)))
            first = self._column_unwrapped(position.lon - reach)
            last = self._column_unwrapped(position.lon + reach)
            if last - first + 1 >= self._columns:
                columns = range(self._columns)
            else:
                columns = sorted({c % self._columns for c in range(first, last + 1)})
        for row in rows:
            for column in columns:
                yield row, column

    def _row(self, lat: float) -> int:
        return min(self._rows - 1, math.floor((lat + 90) / self._cell))

    def _column(self, lon: float) -> int:
        return self._column_unwrapped(lon) % self._columns

    def _column_unwrapped(self, lon: float) -> int:
        return math.floor((lon + 180) / self._cell)


def load_towns(path: Path = TOWNS_FILE) -> tuple[Town, ...]:
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != TOWNS_HEADER:
        raise ValueError("unexpected towns file header")
    towns = []
    for line in lines[1:]:
        name, region, lat, lon, population = line.split("\t")
        towns.append(Town(name, region, LatLon(float(lat), float(lon)), int(population)))
    return tuple(towns)


@functools.cache
def default_town_index() -> GeoNamesTownIndex:
    """Loaded on first use, once per process."""
    return GeoNamesTownIndex(load_towns())
