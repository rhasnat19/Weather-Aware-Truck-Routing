import pytest

from apps.routing import wiring
from apps.routing.domain.places import PlaceSuggestion
from apps.routing.exceptions import ProviderBadResponseError, ProviderUnavailableError
from apps.routing.providers.geonames_towns import GeoNamesTownIndex
from apps.routing.providers.open_meteo import OpenMeteoForecast
from apps.routing.providers.tomtom_routing import TomTomRouting
from apps.routing.providers.tomtom_search import TomTomPlaceSearch
from apps.routing.services import search_places
from apps.routing.tests.fakes import FakePlaceSearch

SUGGESTIONS = [PlaceSuggestion(f"Place {i}, TX, United States", 32.0 + i, -97.0) for i in range(7)]


def test_search_asks_for_five_with_trimmed_text_and_returns_at_most_five() -> None:
    search = FakePlaceSearch(SUGGESTIONS)

    found = search_places(query="  Dallas  ", search=search)

    assert found == SUGGESTIONS[:5]
    assert search.calls == [("Dallas", 5)]


def test_search_results_are_never_cached() -> None:
    search = FakePlaceSearch(SUGGESTIONS)

    search_places(query="Dallas", search=search)
    search_places(query="Dallas", search=search)

    assert search.calls == [("Dallas", 5), ("Dallas", 5)]


@pytest.mark.parametrize(
    "error",
    [ProviderUnavailableError("down"), ProviderBadResponseError("garbled")],
    ids=lambda error: type(error).__name__,
)
def test_search_provider_errors_reach_the_caller(error: Exception) -> None:
    with pytest.raises(type(error)):
        search_places(query="Dallas", search=FakePlaceSearch(error=error))


def test_search_uses_the_wired_provider_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    search = FakePlaceSearch(SUGGESTIONS[:1])
    monkeypatch.setattr(wiring, "place_search_provider", lambda: search)

    assert search_places(query="Dallas") == SUGGESTIONS[:1]


@pytest.mark.parametrize(
    ("build", "kind"),
    [
        (wiring.routing_provider, TomTomRouting),
        (wiring.place_search_provider, TomTomPlaceSearch),
        (wiring.weather_provider, OpenMeteoForecast),
        (wiring.town_index, GeoNamesTownIndex),
    ],
    ids=["routing", "search", "weather", "towns"],
)
def test_wiring_builds_each_real_adapter_once(build: object, kind: type) -> None:
    assert callable(build)

    first, second = build(), build()

    assert isinstance(first, kind)
    assert first is second
