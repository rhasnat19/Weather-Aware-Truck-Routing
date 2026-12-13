import pytest
from django.core.cache import cache
from pytest_django import Settings
from rest_framework.test import APIClient

from apps.routing import services
from apps.routing.domain.places import PlaceSuggestion
from apps.routing.services import weather as weather_service

THROTTLE_KEY = "throttle_place-search_127.0.0.1"


@pytest.fixture(autouse=True)
def stub_search(monkeypatch: pytest.MonkeyPatch, settings: Settings) -> None:
    def fake_search_places(*, query: str) -> list[PlaceSuggestion]:
        return []

    monkeypatch.setattr(services, "search_places", fake_search_places)
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 0}


def test_forecasts_are_not_stored_in_the_default_cache() -> None:
    weather_service.cache.set("weather:v1:probe", 1)

    assert cache.get("weather:v1:probe") is None
    assert weather_service.cache.get("weather:v1:probe") == 1


def test_filling_the_forecast_cache_leaves_throttle_counters_in_place(settings: Settings) -> None:
    APIClient().get("/api/v1/places/", {"q": "Dallas"})
    assert cache.get(THROTTLE_KEY) is not None
    size = settings.CACHES["forecasts"]["OPTIONS"]["MAX_ENTRIES"]
    entries = {f"weather:v1:fill:{i}": i for i in range(size + 500)}

    weather_service.cache.set_many(entries, timeout=600)

    assert cache.get(THROTTLE_KEY) is not None
