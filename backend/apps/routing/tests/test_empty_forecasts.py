"""A forecast with no usable hour is no forecast: not counted, not cached, fetched again."""

import time
from collections.abc import Callable, Collection
from datetime import UTC, datetime, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.routing import wiring
from apps.routing.domain.assessment import NoForecastReason
from apps.routing.domain.geometry import LatLon
from apps.routing.domain.risk import WeatherSample
from apps.routing.exceptions import ProviderUnavailableError
from apps.routing.providers.base import HourlyForecast
from apps.routing.services import weather as weather_service
from apps.routing.services.deadline import Deadline
from apps.routing.services.weather import ForecastWindow, cache_key, fetch_forecasts, snap
from apps.routing.tests.fakes import (
    CALM,
    CHICAGO,
    ST_LOUIS,
    TEN_DAYS_OUT,
    FakeWeather,
    chicago_fakes,
)

WINDOW = ForecastWindow(datetime(2026, 12, 14, 0, tzinfo=UTC), 72)
PLACES = [snap(LatLon(40.0 + i / 100, -90.0)) for i in range(6)]

type Conditions = Callable[[LatLon, datetime], WeatherSample | None]


def nothing(place: LatLon, step: datetime) -> WeatherSample | None:
    return None


def empty_at(empty: Collection[LatLon]) -> Conditions:
    def conditions(place: LatLon, step: datetime) -> WeatherSample | None:
        return None if place in empty else CALM

    return conditions


def fetch(weather: FakeWeather) -> dict[LatLon, HourlyForecast | None]:
    fetched = fetch_forecasts(
        provider=weather,
        places=PLACES,
        window=WINDOW,
        deadline=Deadline.after(5.0, clock=time.monotonic),
    )
    return dict(fetched.forecasts.by_place)


def cached_places() -> set[LatLon]:
    keys = {cache_key(place, WINDOW): place for place in PLACES}
    return {keys[key] for key in weather_service.cache.get_many(list(keys))}


# Service


def test_a_reply_with_nothing_usable_anywhere_is_503_and_caches_nothing() -> None:
    with pytest.raises(ProviderUnavailableError, match="no forecast for any place"):
        fetch(FakeWeather(nothing, last_hour=TEN_DAYS_OUT))

    assert cached_places() == set()


def test_after_an_empty_reply_the_next_plan_asks_the_provider_again() -> None:
    with pytest.raises(ProviderUnavailableError):
        fetch(FakeWeather(nothing, last_hour=TEN_DAYS_OUT))
    recovered = FakeWeather(last_hour=TEN_DAYS_OUT)

    forecasts = fetch(recovered)

    assert sorted(recovered.places_asked, key=str) == sorted(PLACES, key=str)
    assert all(forecast is not None for forecast in forecasts.values())


def test_a_partly_empty_reply_keeps_and_caches_only_the_usable_places() -> None:
    empty = set(PLACES[:2])

    forecasts = fetch(FakeWeather(empty_at(empty), last_hour=TEN_DAYS_OUT))

    assert {place for place, f in forecasts.items() if f is None} == empty
    assert cached_places() == set(PLACES) - empty


def test_only_the_empty_places_are_asked_again_next_time() -> None:
    empty = set(PLACES[:2])
    fetch(FakeWeather(empty_at(empty), last_hour=TEN_DAYS_OUT))
    recovered = FakeWeather(last_hour=TEN_DAYS_OUT)

    fetch(recovered)

    assert set(recovered.places_asked) == empty


def test_an_empty_forecast_found_in_the_cache_is_fetched_again() -> None:
    blank: tuple[float | None, ...] = (None,) * WINDOW.hours
    weather_service.cache.set(
        cache_key(PLACES[0], WINDOW),
        HourlyForecast(WINDOW.start, blank, blank, blank, blank),
        timeout=600,
    )
    weather = FakeWeather(last_hour=TEN_DAYS_OUT)

    forecasts = fetch(weather)

    assert PLACES[0] in weather.places_asked
    assert forecasts[PLACES[0]] is not None


def test_a_forecast_with_some_empty_hours_is_kept_and_cached() -> None:
    cut = WINDOW.start + timedelta(hours=10)

    def until_cut(place: LatLon, step: datetime) -> WeatherSample | None:
        return CALM if step < cut else None

    forecasts = fetch(FakeWeather(until_cut, last_hour=TEN_DAYS_OUT))

    first = forecasts[PLACES[0]]
    assert first is not None
    assert first.wind_mph[9] is not None
    assert first.wind_mph[10] is None
    assert cached_places() == set(PLACES)


# Endpoint


def plan_body() -> dict[str, object]:
    departure = timezone.now().astimezone(UTC).replace(microsecond=0) + timedelta(hours=1)
    return {
        "origin": {"lat": CHICAGO.lat, "lon": CHICAGO.lon},
        "destination": {"lat": ST_LOUIS.lat, "lon": ST_LOUIS.lon},
        "departure_time": departure.isoformat(),
        "load_weight_lb": 42_000,
        "checkpoint_interval_miles": 25,
    }


def horizon() -> datetime:
    return timezone.now().astimezone(UTC) + timedelta(days=10)


def test_the_endpoint_answers_503_when_no_place_has_a_usable_hour(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chicago_fakes(FakeWeather(nothing, last_hour=horizon())).install(monkeypatch)

    response = APIClient().post(reverse("route-plan"), plan_body(), format="json")

    assert response.status_code == 503
    assert response.json()["code"] == "provider_unavailable"


def test_the_endpoint_plans_provisionally_and_asks_again_only_for_empty_places(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Everything south of 40 N comes back empty.
    def north_only(place: LatLon, step: datetime) -> WeatherSample | None:
        return CALM if place.lat >= 40.0 else None

    first = FakeWeather(north_only, last_hour=horizon())
    chicago_fakes(first).install(monkeypatch)

    response = APIClient().post(reverse("route-plan"), plan_body(), format="json")

    body = response.json()
    assert response.status_code == 200
    assert body["recommendation"]["status"] == "provisional"
    reasons = {cp["reason"] for route in body["routes"] for cp in route["checkpoints"]}
    assert NoForecastReason.UNAVAILABLE.value in reasons
    recovered = FakeWeather(last_hour=horizon())
    monkeypatch.setattr(wiring, "weather_provider", lambda: recovered)

    again = APIClient().post(reverse("route-plan"), plan_body(), format="json")

    assert again.status_code == 200
    assert recovered.places_asked
    assert all(place.lat < 40.0 for place in recovered.places_asked)
