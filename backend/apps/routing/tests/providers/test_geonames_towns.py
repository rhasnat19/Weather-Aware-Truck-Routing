import random

import pytest

from apps.routing.domain.geometry import LatLon, haversine_miles
from apps.routing.providers.base import Town
from apps.routing.providers.geonames_towns import (
    GeoNamesTownIndex,
    default_town_index,
    load_towns,
)


def _town(name: str, lat: float, lon: float, population: int = 10_000) -> Town:
    return Town(name=name, region="", position=LatLon(lat, lon), population=population)


def _brute_force(
    towns: tuple[Town, ...], position: LatLon, miles: float
) -> list[tuple[str, float]]:
    found = [(t, haversine_miles(position, t.position)) for t in towns]
    hits = [(t, d) for t, d in found if d <= miles]
    hits.sort(key=lambda item: (item[1], -item[0].population, item[0].name, item[0].region))
    return [(t.name, d) for t, d in hits]


def test_bundled_list_loads_every_row() -> None:
    towns = load_towns()

    assert len(towns) == 9580
    assert all(t.population >= 5000 for t in towns)
    assert {t.region for t in towns if t.name == "Tulsa"} == {"OK"}


def test_canadian_and_mexican_towns_have_no_region_code() -> None:
    towns = {t.name: t for t in load_towns() if t.name in {"Toronto", "Monterrey"}}

    assert towns["Toronto"].region == ""
    assert towns["Monterrey"].region == ""


def test_nearest_town_to_downtown_dallas_is_dallas() -> None:
    found = default_town_index().nearest(position=LatLon(32.7767, -96.797), within_miles=10)

    assert found is not None
    town, miles = found
    assert (town.name, town.region) == ("Dallas", "TX")
    assert miles < 1


def test_nearest_is_none_when_nothing_is_within_the_radius() -> None:
    # Gulf of Mexico, about 200 miles offshore.
    assert default_town_index().nearest(position=LatLon(25.5, -90.0), within_miles=25) is None


def test_within_lists_towns_nearest_first_with_distances() -> None:
    found = default_town_index().within(position=LatLon(32.7767, -96.797), miles=15)

    distances = [miles for _, miles in found]
    assert distances == sorted(distances)
    assert all(miles <= 15 for miles in distances)
    assert {"Dallas", "Irving", "Garland"} <= {town.name for town, _ in found}


@pytest.mark.parametrize("miles", [5, 30, 120], ids=["5-mi", "30-mi", "120-mi"])
def test_grid_lookups_match_a_brute_force_scan(miles: float) -> None:
    towns = load_towns()
    index = GeoNamesTownIndex(towns)
    rng = random.Random(20261213)
    # North America, plus points north of 55 degrees where longitude cells shrink.
    points = [LatLon(rng.uniform(15, 72), rng.uniform(-170, -52)) for _ in range(120)]
    points += [LatLon(rng.uniform(55, 71), rng.uniform(-165, -60)) for _ in range(60)]

    for point in points:
        expected = _brute_force(towns, point, miles)

        found = [(t.name, d) for t, d in index.within(position=point, miles=miles)]

        assert found == expected


def test_lookups_wrap_across_the_antimeridian() -> None:
    index = GeoNamesTownIndex([_town("East", 51.8, 179.9), _town("West", 51.8, -179.9)])

    found = index.within(position=LatLon(51.8, 179.98), miles=20)

    assert [t.name for t, _ in found] == ["East", "West"]


def test_lookups_near_a_pole_search_every_longitude() -> None:
    index = GeoNamesTownIndex([_town("Far side", 89.9, 120.0), _town("Too far", 88.0, 0.0)])

    found = index.within(position=LatLon(89.95, -60.0), miles=15)

    assert [t.name for t, _ in found] == ["Far side"]


def test_ties_go_to_the_larger_town() -> None:
    index = GeoNamesTownIndex(
        [
            _town("Small", 40.0, -100.1, population=6_000),
            _town("Large", 40.0, -99.9, population=60_000),
        ]
    )

    found = index.nearest(position=LatLon(40.0, -100.0), within_miles=20)

    assert found is not None
    assert found[0].name == "Large"


@pytest.mark.parametrize(
    ("position", "miles"),
    [
        (LatLon(float("nan"), 0), 5),
        (LatLon(0, 181), 5),
        (LatLon(0, 0), -1),
        (LatLon(0, 0), float("inf")),
    ],
    ids=["nan-position", "longitude-out-of-range", "negative-radius", "infinite-radius"],
)
def test_invalid_lookups_are_refused(position: LatLon, miles: float) -> None:
    index = GeoNamesTownIndex([])

    with pytest.raises(ValueError, match=r"position|radius"):
        index.within(position=position, miles=miles)
