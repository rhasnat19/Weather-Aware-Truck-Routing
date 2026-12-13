from collections.abc import Sequence
from dataclasses import dataclass

# Towns this close to either end, as a share of the route's length, are its ends, not its way.
END_MARGIN_FRACTION = 0.15
MAX_TOWNS_IN_NAME = 2


@dataclass(frozen=True, slots=True)
class TownOnRoute:
    """A town near a route: its display name, how far along the route it is, and its size."""

    name: str
    mile: float
    population: int


def name_routes(
    towns_by_route: Sequence[Sequence[TownOnRoute]], *, lengths_miles: Sequence[float]
) -> tuple[str | None, ...]:
    """Via names from the largest towns away from the ends, led by one no other route passes."""
    if len(towns_by_route) != len(lengths_miles):
        raise ValueError("towns_by_route and lengths_miles need one entry per route")
    names: list[str | None] = []
    for index, (towns, length) in enumerate(zip(towns_by_route, lengths_miles, strict=True)):
        elsewhere = {
            town.name
            for other, other_towns in enumerate(towns_by_route)
            if other != index
            for town in other_towns
        }
        margin = END_MARGIN_FRACTION * length
        candidates: dict[str, TownOnRoute] = {}
        for town in towns:
            if margin < town.mile < length - margin:
                candidates.setdefault(town.name, town)
        if not candidates:
            names.append(None)
            continue
        largest = sorted(candidates.values(), key=lambda t: (-t.population, t.mile, t.name))
        lead = next((t for t in largest if t.name not in elsewhere), largest[0])
        picked = [lead, *[t for t in largest if t is not lead][: MAX_TOWNS_IN_NAME - 1]]
        names.append(f"Via {' & '.join(t.name for t in sorted(picked, key=lambda t: t.mile))}")
    return tuple(names)
