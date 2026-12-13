import pytest

from apps.routing.domain.naming import TownOnRoute, name_routes

T = TownOnRoute
# Chicago to St. Louis, about 300 miles; miles and populations are rounded.
VIA_I55 = (
    T("Chicago", 0.0, 2_700_000),
    T("Joliet", 40.0, 150_000),
    T("Bloomington", 130.0, 78_000),
    T("Lincoln", 160.0, 13_000),
    T("Springfield", 200.0, 114_000),
    T("Edwardsville", 280.0, 26_000),
    T("St. Louis", 298.0, 300_000),
)
VIA_I57 = (
    T("Chicago", 0.0, 2_700_000),
    T("Kankakee", 60.0, 24_000),
    T("Champaign", 135.0, 88_000),
    T("Mattoon", 180.0, 17_000),
    T("Effingham", 205.0, 12_000),
    T("St. Louis", 290.0, 300_000),
)
VIA_PEORIA = (
    T("Chicago", 0.0, 2_700_000),
    T("Joliet", 40.0, 150_000),
    T("Peoria", 165.0, 113_000),
    T("Springfield", 230.0, 114_000),
    T("Jacksonville", 250.0, 18_000),
    T("St. Louis", 330.0, 300_000),
)


def test_a_route_is_named_after_its_two_largest_towns_away_from_its_ends() -> None:
    assert name_routes([VIA_I55], lengths_miles=[300.0]) == ("Via Bloomington & Springfield",)


def test_the_named_towns_read_in_route_order() -> None:
    towns = (T("Bigtown", 200.0, 500_000), T("Smallville", 100.0, 20_000))

    assert name_routes([towns], lengths_miles=[300.0]) == ("Via Smallville & Bigtown",)


def test_one_town_away_from_the_ends_gives_a_one_town_name() -> None:
    towns = (T("Origin", 5.0, 900_000), T("Tulsa", 120.0, 400_000), T("End", 290.0, 50_000))

    assert name_routes([towns], lengths_miles=[300.0]) == ("Via Tulsa",)


@pytest.mark.parametrize(
    "towns",
    [(), (T("Origin", 0.0, 900_000), T("Suburb", 44.9, 50_000), T("End", 256.0, 70_000))],
    ids=["no-towns", "only-near-the-ends"],
)
def test_a_route_with_no_town_along_its_way_is_unnamed(towns: tuple[TownOnRoute, ...]) -> None:
    assert name_routes([towns], lengths_miles=[300.0]) == (None,)


@pytest.mark.parametrize(
    ("mile", "named"),
    [(45.0, False), (45.1, True), (254.9, True), (255.0, False)],
    ids=lambda v: str(v),
)
def test_towns_within_15_percent_of_the_length_of_an_end_do_not_count(
    mile: float, named: bool
) -> None:
    names = name_routes([(T("Edge", mile, 10_000),)], lengths_miles=[300.0])

    assert names == (("Via Edge",) if named else (None,))


def test_the_largest_town_only_this_route_passes_leads_the_name() -> None:
    first = (
        T("Shared City", 100.0, 900_000),
        T("Quiet Town", 150.0, 8_000),
        T("Hamlet", 200.0, 900),
    )
    second = (T("Shared City", 110.0, 900_000), T("Other Town", 160.0, 9_000))

    names = name_routes([first, second], lengths_miles=[300.0, 300.0])

    assert names == ("Via Shared City & Quiet Town", "Via Shared City & Other Town")


def test_three_routes_get_three_different_names_when_the_towns_allow() -> None:
    names = name_routes([VIA_I55, VIA_I57, VIA_PEORIA], lengths_miles=[300.0, 290.0, 330.0])

    assert names == (
        "Via Bloomington & Springfield",
        "Via Kankakee & Champaign",
        "Via Peoria & Springfield",
    )
    assert len(set(names)) == 3


def test_without_a_town_of_its_own_a_route_takes_the_two_largest() -> None:
    first = (T("Big", 100.0, 500_000), T("Mid", 150.0, 50_000), T("Small", 200.0, 5_000))
    second = (*first, T("Own", 180.0, 1_000))

    names = name_routes([first, second], lengths_miles=[300.0, 300.0])

    assert names == ("Via Big & Mid", "Via Big & Own")


def test_a_town_listed_twice_counts_once() -> None:
    towns = (T("Tulsa", 120.0, 400_000), T("Tulsa", 121.0, 400_000))

    assert name_routes([towns], lengths_miles=[300.0]) == ("Via Tulsa",)


def test_names_need_one_length_per_route() -> None:
    with pytest.raises(ValueError, match="one entry per route"):
        name_routes([VIA_I55, VIA_I57], lengths_miles=[300.0])
