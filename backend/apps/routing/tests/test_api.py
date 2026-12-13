import math
import re
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from pytest_django import Settings
from rest_framework.test import APIClient

from apps.core.exceptions import ServiceError
from apps.routing import services
from apps.routing.domain.geometry import LatLon
from apps.routing.domain.places import PlaceSuggestion
from apps.routing.domain.plan import CheckpointInterval, RoutePlan
from apps.routing.domain.risk import RiskLevel
from apps.routing.exceptions import (
    NoRouteFoundError,
    ProviderBadResponseError,
    ProviderUnavailableError,
    RoutingTimeoutError,
    TripTooLongError,
)
from apps.routing.serializers import RISK_LEVEL_CHOICES, RiskLevelField
from apps.routing.tests.sample_plans import plan_recommended

SECRET = "sentinel-key-do-not-log https://api.provider.example/x?key=sentinel-key-do-not-log"
RISK_LEVELS = {"low", "moderate", "high", "severe", "no_travel"}
UTC_ISO = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")


def plan_body(**overrides: object) -> dict[str, object]:
    departure = timezone.now().astimezone(UTC).replace(microsecond=0) + timedelta(hours=1)
    body: dict[str, object] = {
        "origin": {"lat": 41.87811, "lon": -87.6298},
        "destination": {"lat": 38.627, "lon": -90.1994},
        "departure_time": departure.isoformat(),
        "load_weight_lb": 42_000,
        "checkpoint_interval_miles": 25,
    }
    body.update(overrides)
    return body


@pytest.fixture
def stub_plan(monkeypatch: pytest.MonkeyPatch) -> dict[str, object]:
    calls: dict[str, object] = {}

    def fake_plan_routes(**kwargs: object) -> RoutePlan:
        calls.update(kwargs)
        return plan_recommended()

    monkeypatch.setattr(services, "plan_routes", fake_plan_routes)
    return calls


@pytest.fixture(params=[False, True], ids=["debug-off", "debug-on"])
def debug(request: pytest.FixtureRequest, settings: Settings) -> bool:
    settings.DEBUG = request.param
    return bool(request.param)


def _decimals(value: float) -> int:
    text = repr(value)
    return len(text.split(".")[1]) if "." in text and "e" not in text else 0


def test_plan_returns_the_serialized_plan_with_units(stub_plan: dict[str, object]) -> None:
    response = APIClient().post(reverse("route-plan"), plan_body(), format="json")

    assert response.status_code == 200
    assert response["Content-Type"] == "application/json"
    body = response.json()
    assert set(body) == {
        "departure_time",
        "load_weight_lb",
        "checkpoint_interval_miles",
        "recommendation",
        "routes",
        "heatmap",
        "attributions",
    }
    assert body["departure_time"] == "2026-12-14T12:00:00Z"
    assert body["checkpoint_interval_miles"] == 25
    assert body["recommendation"]["status"] == "recommended"
    assert body["recommendation"]["decided_by"] == "severe_miles"
    route = body["routes"][0]
    assert route["geometry"][0] == [-87.6298, 41.87811]
    assert len(route["hourly"]) == 49
    assert UTC_ISO.match(route["arrival_time"])
    assert all(UTC_ISO.match(cp["eta"]) for cp in route["checkpoints"])
    assert {cp["risk_level"] for r in body["routes"] for cp in r["checkpoints"]} <= RISK_LEVELS
    assert {cp["weather"]["wind_level"] for cp in route["checkpoints"]} <= RISK_LEVELS
    assert all(len(cell["levels"]) == 49 for cell in body["heatmap"]["cells"])


def test_plan_coordinates_are_rounded_to_five_decimals(stub_plan: dict[str, object]) -> None:
    body = APIClient().post(reverse("route-plan"), plan_body(), format="json").json()

    coordinates = [
        value
        for route in body["routes"]
        for value in [
            *(v for pair in route["geometry"] for v in pair),
            *(cp[k] for cp in route["checkpoints"] for k in ("lat", "lon")),
            *(hour[k] for hour in route["hourly"] for k in ("lat", "lon")),
        ]
    ]
    assert coordinates
    assert max(_decimals(value) for value in coordinates) <= 5


def test_plan_passes_validated_domain_values_to_the_service(stub_plan: dict[str, object]) -> None:
    departure = timezone.now().astimezone(UTC).replace(microsecond=0) + timedelta(hours=2)
    local = departure.astimezone(timezone.get_fixed_timezone(-300)).isoformat()

    APIClient().post(reverse("route-plan"), plan_body(departure_time=local), format="json")

    assert stub_plan == {
        "origin": LatLon(41.87811, -87.6298),
        "destination": LatLon(38.627, -90.1994),
        "departure": departure,
        "load_lb": 42_000,
        "interval_mi": CheckpointInterval.MILES_25,
    }
    assert isinstance(stub_plan["departure"], datetime)
    assert stub_plan["departure"].tzinfo is UTC


def test_plan_with_non_finite_number_is_a_500_not_invalid_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    broken = plan_recommended()
    broken = replace(
        broken, routes=(replace(broken.routes[0], average_risk=math.nan), *broken.routes[1:])
    )
    monkeypatch.setattr(services, "plan_routes", lambda **kwargs: broken)

    response = APIClient().post(reverse("route-plan"), plan_body(), format="json")

    assert response.status_code == 500
    assert response.json()["code"] == "server_error"


def test_place_search_returns_rounded_suggestions(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def fake_search_places(*, query: str) -> list[PlaceSuggestion]:
        calls.append(query)
        return [PlaceSuggestion("Dallas, TX, United States", 32.776634, -96.796989)]

    monkeypatch.setattr(services, "search_places", fake_search_places)

    response = APIClient().get(reverse("place-search"), {"q": "  Dallas  "})

    assert response.status_code == 200
    assert response.json() == {
        "results": [{"label": "Dallas, TX, United States", "lat": 32.77663, "lon": -96.79699}]
    }
    assert calls == ["Dallas"]


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (NoRouteFoundError, 400, "no_route_found"),
        (TripTooLongError, 400, "trip_too_long"),
        (ProviderBadResponseError, 502, "provider_bad_response"),
        (ProviderUnavailableError, 503, "provider_unavailable"),
        (RoutingTimeoutError, 504, "routing_timeout"),
    ],
    ids=lambda v: v.__name__ if isinstance(v, type) else str(v),
)
def test_service_errors_map_to_fixed_envelopes(
    monkeypatch: pytest.MonkeyPatch, error: type[ServiceError], status: int, code: str
) -> None:
    def failing_plan_routes(**kwargs: object) -> RoutePlan:
        raise error(SECRET)

    monkeypatch.setattr(services, "plan_routes", failing_plan_routes)

    response = APIClient().post(reverse("route-plan"), plan_body(), format="json")

    assert response.status_code == status
    assert response.json() == {"code": code, "message": error.message, "fields": {}}
    assert "sentinel" not in response.content.decode()


def test_risk_level_field_refuses_a_non_level() -> None:
    field = RiskLevelField(choices=RISK_LEVEL_CHOICES)

    with pytest.raises(TypeError, match="expected a RiskLevel, got str"):
        field.to_representation("high")


@pytest.mark.parametrize(
    ("level", "expected"),
    [(RiskLevel.LOW, "low"), (RiskLevel.NO_TRAVEL, "no_travel"), (2, "high")],
    ids=["low", "no-travel", "plain-int"],
)
def test_risk_level_field_writes_the_string_value(level: int, expected: str) -> None:
    assert RiskLevelField(choices=RISK_LEVEL_CHOICES).to_representation(level) == expected


def test_trip_too_long_message_suggests_a_wider_interval() -> None:
    assert "wider checkpoint interval" in TripTooLongError.message


def test_unexpected_error_is_a_json_500_without_its_text(
    debug: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    def crashing_plan_routes(**kwargs: object) -> RoutePlan:
        raise KeyError(SECRET)

    monkeypatch.setattr(services, "plan_routes", crashing_plan_routes)

    response = APIClient().post(reverse("route-plan"), plan_body(), format="json")

    assert response.status_code == 500
    assert response["Content-Type"] == "application/json"
    assert response.json() == {
        "code": "server_error",
        "message": "Something went wrong on our side. Try again in a minute.",
        "fields": {},
    }
    assert "sentinel" not in response.content.decode()
    assert "Traceback" not in response.content.decode()


def test_nested_validation_errors_use_dotted_paths() -> None:
    body = plan_body(origin={"lat": 91, "lon": "east"}, load_weight_lb=0)

    response = APIClient().post(reverse("route-plan"), body, format="json")

    assert response.status_code == 400
    payload = response.json()
    assert payload["code"] == "validation_error"
    assert payload["message"] == "Some fields need attention."
    assert set(payload["fields"]) == {"origin.lat", "origin.lon", "load_weight_lb"}


def test_cross_field_error_lands_in_non_field_errors() -> None:
    same = {"lat": 41.87811, "lon": -87.6298}

    response = APIClient().post(
        reverse("route-plan"), plan_body(origin=same, destination=same), format="json"
    )

    assert response.status_code == 400
    assert response.json()["fields"] == {
        "non_field_errors": ["Origin and destination must be at least 1 mile apart."]
    }


@pytest.mark.parametrize(
    ("raw_body", "status", "code"),
    [
        ('{"origin": ', 400, "parse_error"),
        ('{"origin": {"lat": NaN, "lon": 1}}', 400, "parse_error"),
        ('{"origin": {"lat": Infinity, "lon": 1}}', 400, "parse_error"),
        ('{"origin": {"lat": 1e999, "lon": 1}}', 400, "validation_error"),
    ],
    ids=["truncated", "nan-literal", "infinity-literal", "overflow"],
)
def test_malformed_or_non_finite_json_is_rejected(raw_body: str, status: int, code: str) -> None:
    response = APIClient().post(reverse("route-plan"), raw_body, content_type="application/json")

    assert response.status_code == status
    assert response.json()["code"] == code


def test_overflowing_coordinate_is_reported_on_its_field() -> None:
    response = APIClient().post(
        reverse("route-plan"),
        '{"origin": {"lat": 1e999, "lon": 1}}',
        content_type="application/json",
    )

    assert response.json()["fields"]["origin.lat"] == ["A valid number is required."]


@pytest.mark.parametrize(
    ("content_type", "raw_body"),
    [
        ("application/x-www-form-urlencoded", "load_weight_lb=1"),
        ("multipart/form-data; boundary=x", "--x--"),
        ("text/plain", "hello"),
    ],
    ids=["form", "multipart", "text"],
)
def test_non_json_body_is_unsupported(content_type: str, raw_body: str) -> None:
    response = APIClient().post(reverse("route-plan"), raw_body, content_type=content_type)

    assert response.status_code == 415
    assert response.json() == {
        "code": "unsupported_media_type",
        "message": "Send the request body as JSON (Content-Type: application/json).",
        "fields": {},
    }


@pytest.mark.parametrize(
    ("method", "url_name"),
    [
        ("get", "route-plan"),
        ("put", "route-plan"),
        ("post", "place-search"),
        ("delete", "place-search"),
    ],
)
def test_wrong_method_gets_405_envelope(method: str, url_name: str) -> None:
    response = getattr(APIClient(), method)(reverse(url_name))

    assert response.status_code == 405
    assert response.json() == {
        "code": "method_not_allowed",
        "message": "This address does not accept that method.",
        "fields": {},
    }


def test_unacceptable_accept_header_gets_406_envelope() -> None:
    response = APIClient().get(
        reverse("place-search"), {"q": "Dallas"}, headers={"accept": "text/csv"}
    )

    assert response.status_code == 406
    assert response.json()["code"] == "not_acceptable"


def test_place_search_validation_error_names_the_field() -> None:
    response = APIClient().get(reverse("place-search"), {"q": "ab"})

    assert response.status_code == 400
    assert list(response.json()["fields"]) == ["q"]
