"""Town names for a plan from the bundled index: route names and the nearest town to a point."""

from collections.abc import Sequence

from apps.routing.domain.geometry import LatLon, RouteLine, even_marks, points_along
from apps.routing.domain.naming import TownOnRoute, name_routes
from apps.routing.domain.plan import NearbyPlace
from apps.routing.providers.base import Town, TownIndex

# Beyond this a checkpoint or the truck shows no town.
NEARBY_RADIUS_MILES = 25.0
# A route passes a town that lies within this distance of a point sampled along it.
PASSES_WITHIN_MILES = 5.0
PASSES_SAMPLE_MILES = 5.0
DISTANCE_DIGITS = 1


def town_label(town: Town) -> str:
    return f"{town.name}, {town.region}" if town.region else town.name


class NearbyTowns:
    """Nearest-town lookups for one plan, memoised by position."""

    def __init__(self, index: TownIndex, *, radius_miles: float = NEARBY_RADIUS_MILES) -> None:
        self._index = index
        self._radius = radius_miles
        self._found: dict[LatLon, NearbyPlace | None] = {}

    def near(self, point: LatLon) -> NearbyPlace | None:
        if point not in self._found:
            nearest = self._index.nearest(position=point, within_miles=self._radius)
            self._found[point] = (
                None
                if nearest is None
                else NearbyPlace(town_label(nearest[0]), round(nearest[1], DISTANCE_DIGITS))
            )
        return self._found[point]

    @property
    def named_any(self) -> bool:
        return any(place is not None for place in self._found.values())


def route_names(lines: Sequence[RouteLine], index: TownIndex) -> tuple[str | None, ...]:
    return name_routes(
        [towns_passed(line, index) for line in lines],
        lengths_miles=[line.length_miles for line in lines],
    )


def towns_passed(line: RouteLine, index: TownIndex) -> list[TownOnRoute]:
    """Each town near the route once, at the mile of the sample closest to it."""
    marks = even_marks(line.length_miles, PASSES_SAMPLE_MILES)
    closest: dict[Town, tuple[float, TownOnRoute]] = {}
    for mile, point in zip(marks, points_along(line, marks), strict=True):
        for town, distance in index.within(position=point, miles=PASSES_WITHIN_MILES):
            known = closest.get(town)
            if known is None or distance < known[0]:
                closest[town] = (distance, TownOnRoute(town.name, mile, town.population))
    return [town for _, town in closest.values()]
