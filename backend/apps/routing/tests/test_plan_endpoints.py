"""Both endpoints through the real views, serializers and services, over fake providers."""

import math
import re
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from django.urls import reverse
from django.utils import timezone
from pytest_django import Settings
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from apps.core.exceptions import ServiceError
from apps.routing import services
from apps.routing.domain.geometry import LatLon
from apps.routing.domain.places import PlaceSuggestion
from apps.routing.domain.plan import RoutePlan
from apps.routing.exceptions import (
    NoRouteFoundError,
    ProviderBadResponseError,
    ProviderUnavailableError,
    TripTooLongError,
)
from apps.routing.services.planning import plan_routes as real_plan_routes
from apps.routing.tests.fakes import (
    CHICAGO,
    ST_LOUIS,
    FakePlaceSearch,
    FakeRouting,
    Fakes,
    FakeWeather,
    alternative_routes,
    chicago_fakes,
)
from apps.routing.tests.plan_invariants import MILES_SUM_TOLERANCE, check_plan_invariants

RISK_LEVELS = {"low", "moderate", "high", "severe", "no_travel"}
WHOLE_SECOND_UTC = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")


def now() -> datetime:
    return timezone.now().astimezone(UTC).replace(microsecond=0)


def plan_body(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "origin": {"lat": CHICAGO.lat, "lon": CHICAGO.lon},
        "destination": {"lat": ST_LOUIS.lat, "lon": ST_LOUIS.lon},
        "departure_time": (now() + timedelta(hours=1)).isoformat(),
        "load_weight_lb": 42_000,
        "checkpoint_interval_miles": 25,
    }
    body.update(overrides)
    return body


def live_weather(*, down: bool = False) -> FakeWeather:
    horizon = now() + timedelta(days=10)
    return FakeWeather(last_hour=horizon, fail_batch=(lambda batch: True) if down else None)


@pytest.fixture
def fakes(monkeypatch: pytest.MonkeyPatch) -> Fakes:
    installed = chicago_fakes(live_weather())
    installed.install(monkeypatch)
    return installed


type Json = dict[str, Any]


def post_plan(**overrides: object) -> tuple[int, Json]:
    response = APIClient().post(reverse("route-plan"), plan_body(**overrides), format="json")
    assert response["Content-Type"] == "application/json"
    body: Json = response.json()
    return int(response.status_code), body


def utc_instant(value: object) -> datetime:
    assert isinstance(value, str)
    assert value.endswith("Z")
    parsed = datetime.fromisoformat(value)
    assert parsed.utcoffset() == timedelta(0)
    assert parsed.microsecond == 0, f"{value} has a fraction of a second"
    return parsed


def decimals(value: float) -> int:
    text = repr(value)
    return len(text.split(".")[1]) if "." in text and "e" not in text else 0


def test_plan_answers_ranked_routes_in_api_units(fakes: Fakes) -> None:
    status, body = post_plan()

    assert status == 200
    assert set(body) == {
        "departure_time",
        "load_weight_lb",
        "checkpoint_interval_miles",
        "recommendation",
        "routes",
        "heatmap",
        "attributions",
    }
    routes = body["routes"]
    assert [route["id"] for route in routes] == ["A", "B", "C"]
    assert sorted(route["rank"] for route in routes) == [1, 2, 3]
    departure = utc_instant(body["departure_time"])
    for route in routes:
        assert 200 < route["distance_miles"] < 400
        assert isinstance(route["travel_time_s"], int)
        assert utc_instant(route["arrival_time"]) == departure + timedelta(
            seconds=route["travel_time_s"]
        )
        assert len(route["hourly"]) == 49
        assert all(len(pair) == 2 for pair in route["geometry"])
        assert max(decimals(v) for pair in route["geometry"] for v in pair) <= 5
        assert math.isclose(
            sum(route["miles_by_level"].values()),
            route["distance_miles"],
            abs_tol=MILES_SUM_TOLERANCE,
        )
        etas = [utc_instant(cp["eta"]) for cp in route["checkpoints"]]
        assert etas == sorted(etas)
        assert {cp["risk_level"] for cp in route["checkpoints"]} <= RISK_LEVELS
    heatmap = body["heatmap"]
    assert heatmap["available_hours"] == 49
    assert all(len(cell["levels"]) == 49 for cell in heatmap["cells"])
    assert [a["label"] for a in body["attributions"]] == [
        "Routes and places © TomTom",
        "Weather data by Open-Meteo.com (CC BY 4.0)",
    ]


def test_a_departure_with_microseconds_gives_a_plan_in_whole_seconds(
    fakes: Fakes, monkeypatch: pytest.MonkeyPatch
) -> None:
    plans: list[RoutePlan] = []

    def recording(**kwargs: Any) -> RoutePlan:
        plan = real_plan_routes(**kwargs)
        plans.append(plan)
        return plan

    monkeypatch.setattr(services, "plan_routes", recording)
    departure = now() + timedelta(hours=1, microseconds=289_631)

    status, body = post_plan(departure_time=departure.isoformat())

    assert status == 200
    assert body["departure_time"] == departure.replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")
    times = [body["departure_time"]]
    for route in body["routes"]:
        times.append(route["arrival_time"])
        times.extend(cp["eta"] for cp in route["checkpoints"])
    assert all(WHOLE_SECOND_UTC.match(value) for value in times)
    assert len(plans) == 1
    assert check_plan_invariants(plans[0]) == []


def test_plan_passes_the_validated_request_to_the_router(fakes: Fakes) -> None:
    departure = now() + timedelta(hours=3)

    post_plan(
        departure_time=departure.astimezone(timezone.get_fixed_timezone(-360)).isoformat(),
        load_weight_lb=80_000,
        checkpoint_interval_miles=50,
    )

    call = fakes.routing.calls[0]
    assert (call.origin, call.destination) == (CHICAGO, ST_LOUIS)
    assert call.departure == departure
    assert call.gross_weight_lb == 115_000


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (NoRouteFoundError("none"), 400, "no_route_found"),
        (ProviderUnavailableError("down"), 503, "provider_unavailable"),
        (ProviderBadResponseError("garbled"), 502, "provider_bad_response"),
    ],
    ids=["no-route", "routing-down", "routing-garbled"],
)
def test_routing_failures_answer_their_envelope(
    monkeypatch: pytest.MonkeyPatch, error: ServiceError, status: int, code: str
) -> None:
    fakes = chicago_fakes(live_weather())
    fakes.routing = FakeRouting((), error=error)
    fakes.install(monkeypatch)

    response_status, body = post_plan()

    assert response_status == status
    assert body == {"code": code, "message": type(error).message, "fields": {}}
    assert fakes.weather.calls == []


def test_weather_down_everywhere_answers_provider_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chicago_fakes(live_weather(down=True)).install(monkeypatch)

    status, body = post_plan()

    assert status == 503
    assert body == {
        "code": "provider_unavailable",
        "message": ProviderUnavailableError.message,
        "fields": {},
    }


def test_an_oversized_trip_answers_trip_too_long_without_weather(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    far = LatLon(40.7128, -74.006)
    dallas = LatLon(32.7767, -96.797)
    fakes = Fakes(
        routing=FakeRouting(alternative_routes(dallas, far, spread_miles=80, spacing_miles=0.5)),
        weather=live_weather(),
    )
    fakes.install(monkeypatch)

    status, body = post_plan(
        origin={"lat": dallas.lat, "lon": dallas.lon},
        destination={"lat": far.lat, "lon": far.lon},
        checkpoint_interval_miles=10,
    )

    assert status == 400
    assert body == {"code": "trip_too_long", "message": TripTooLongError.message, "fields": {}}
    assert fakes.weather.calls == []


def test_partial_weather_answers_a_provisional_plan(monkeypatch: pytest.MonkeyPatch) -> None:
    weather = FakeWeather(
        last_hour=now() + timedelta(days=10),
        max_places_per_request=5,
        fail_batch=lambda batch: any(place.lon < -89.8 for place in batch),
    )
    chicago_fakes(weather).install(monkeypatch)

    status, body = post_plan()

    assert status == 200
    assert body["recommendation"]["status"] == "provisional"
    reasons = {cp["reason"] for route in body["routes"] for cp in route["checkpoints"]}
    assert "Forecast unavailable" in reasons


def test_without_a_tomtom_key_both_endpoints_answer_provider_unavailable(
    settings: Settings,
) -> None:
    settings.TOMTOM_API_KEY = ""
    client = APIClient()

    plan = client.post(reverse("route-plan"), plan_body(), format="json")
    search = client.get(reverse("place-search"), {"q": "Dallas"})

    for response in (plan, search):
        assert response.status_code == 503
        assert response.json()["code"] == "provider_unavailable"


def test_search_answers_at_most_five_rounded_suggestions(fakes: Fakes) -> None:
    fakes.search = FakePlaceSearch(
        [PlaceSuggestion(f"Dallas {i}, TX, United States", 32.776634, -96.796989) for i in range(7)]
    )
    response = APIClient().get(reverse("place-search"), {"q": " Dallas "})

    assert response.status_code == 200
    results = response.json()["results"]
    assert len(results) == 5
    assert results[0] == {"label": "Dallas 0, TX, United States", "lat": 32.77663, "lon": -96.79699}
    assert fakes.search.calls == [("Dallas", 5)]


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (ProviderUnavailableError("down"), 503, "provider_unavailable"),
        (ProviderBadResponseError("garbled"), 502, "provider_bad_response"),
    ],
    ids=["search-down", "search-garbled"],
)
def test_search_failures_answer_their_envelope(
    fakes: Fakes, error: ServiceError, status: int, code: str
) -> None:
    fakes.search = FakePlaceSearch(error=error)

    response = APIClient().get(reverse("place-search"), {"q": "Dallas"})

    assert response.status_code == status
    assert response.json() == {"code": code, "message": type(error).message, "fields": {}}


def test_plans_over_the_route_plan_rate_are_throttled(
    fakes: Fakes, monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> None:
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 0}
    rates = {
        "anon": "1000/min",
        "route-plan": "2/min",
        "place-search": "60/min",
        "route-plan-daily": "1000/day",
        "place-search-daily": "1000/day",
    }
    monkeypatch.setattr(SimpleRateThrottle, "THROTTLE_RATES", rates)
    client = APIClient()

    statuses = [
        client.post(reverse("route-plan"), plan_body(), format="json").status_code for _ in range(3)
    ]

    assert statuses == [200, 200, 429]
    assert len(fakes.routing.calls) == 2


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("load_weight_lb", 0),
        ("load_weight_lb", 80_001),
        ("checkpoint_interval_miles", 15),
        ("origin", {"lat": 91, "lon": 0}),
    ],
    ids=["load-zero", "load-over-80000-lb", "interval-15", "latitude-91"],
)
def test_out_of_bounds_requests_never_reach_a_provider(
    fakes: Fakes, field: str, value: object
) -> None:
    status, body = post_plan(**{field: value})

    assert status == 400
    assert body["code"] == "validation_error"
    assert fakes.routing.calls == []


def test_a_load_over_80000_lb_answers_the_federal_limit_message(fakes: Fakes) -> None:
    status, body = post_plan(load_weight_lb=80_001)

    assert status == 400
    assert body == {
        "code": "validation_error",
        "message": "Some fields need attention.",
        "fields": {
            "load_weight_lb": [
                "Over the 80,000 lb federal gross limit. Heavier loads need a state oversize "
                "permit, which this app does not plan."
            ]
        },
    }
