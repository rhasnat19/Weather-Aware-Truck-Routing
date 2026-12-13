from datetime import UTC, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from pytest_django import Settings
from rest_framework.settings import api_settings
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle, SimpleRateThrottle
from rest_framework.views import APIView

from apps.core.throttling import DailyScopedRateThrottle
from apps.routing import services
from apps.routing.domain.places import PlaceSuggestion
from apps.routing.domain.plan import RoutePlan
from apps.routing.tests.sample_plans import plan_recommended
from apps.routing.views import PlaceSearchView, RoutePlanView

LIMIT = 3


def set_rates(monkeypatch: pytest.MonkeyPatch, *, per_minute: int, per_day: int) -> None:
    # DRF binds THROTTLE_RATES at import, so settings overrides alone would not reach it.
    rates = {
        "anon": "1000/min",
        "route-plan": f"{per_minute}/min",
        "place-search": f"{per_minute}/min",
        "route-plan-daily": f"{per_day}/day",
        "place-search-daily": f"{per_day}/day",
    }
    monkeypatch.setattr(SimpleRateThrottle, "THROTTLE_RATES", rates)


@pytest.fixture(autouse=True)
def tight_rates(monkeypatch: pytest.MonkeyPatch) -> None:
    set_rates(monkeypatch, per_minute=LIMIT, per_day=1000)


@pytest.fixture(autouse=True)
def stub_services(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_plan_routes(**kwargs: object) -> RoutePlan:
        return plan_recommended()

    def fake_search_places(*, query: str) -> list[PlaceSuggestion]:
        return []

    monkeypatch.setattr(services, "plan_routes", fake_plan_routes)
    monkeypatch.setattr(services, "search_places", fake_search_places)


@pytest.fixture
def no_proxies(settings: Settings) -> None:
    # Pinned because the local env file may set a different hop count.
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 0}


def plan_body() -> dict[str, object]:
    return {
        "origin": {"lat": 41.87811, "lon": -87.6298},
        "destination": {"lat": 38.627, "lon": -90.1994},
        "departure_time": (timezone.now().astimezone(UTC) + timedelta(hours=1)).isoformat(),
        "load_weight_lb": 42_000,
        "checkpoint_interval_miles": 25,
    }


def call(client: APIClient, url_name: str, forwarded_for: str | None = None) -> int:
    headers = {"X-Forwarded-For": forwarded_for} if forwarded_for else {}
    if url_name == "route-plan":
        response = client.post(reverse(url_name), plan_body(), format="json", headers=headers)
    else:
        response = client.get(reverse(url_name), {"q": "Dallas"}, headers=headers)
    return int(response.status_code)


@pytest.mark.parametrize("url_name", ["route-plan", "place-search"])
def test_request_over_scope_limit_gets_429_envelope(url_name: str, no_proxies: None) -> None:
    client = APIClient()
    statuses = [call(client, url_name) for _ in range(LIMIT)]

    if url_name == "route-plan":
        response = client.post(reverse(url_name), plan_body(), format="json")
    else:
        response = client.get(reverse(url_name), {"q": "Dallas"})

    assert statuses == [200] * LIMIT
    assert response.status_code == 429
    assert response.json() == {
        "code": "throttled",
        "message": "Too many requests. Wait a moment and try again.",
        "fields": {},
    }
    assert int(response["Retry-After"]) > 0


@pytest.mark.parametrize(
    ("num_proxies", "forwarded_for"),
    [(0, "198.51.100.{n}"), (1, "198.51.100.{n}, 203.0.113.7")],
    ids=["no-proxy", "one-proxy"],
)
@pytest.mark.parametrize("url_name", ["route-plan", "place-search"])
def test_changing_x_forwarded_for_does_not_reset_the_count(
    settings: Settings, url_name: str, num_proxies: int, forwarded_for: str
) -> None:
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": num_proxies}
    client = APIClient()

    statuses = [call(client, url_name, forwarded_for.format(n=n)) for n in range(LIMIT + 2)]

    assert statuses == [200] * LIMIT + [429, 429]


def test_distinct_clients_behind_the_proxy_have_their_own_counters(settings: Settings) -> None:
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}
    client = APIClient()

    first = [call(client, "place-search", "203.0.113.7") for _ in range(LIMIT + 1)]
    second = call(client, "place-search", "203.0.113.8")

    assert first == [200] * LIMIT + [429]
    assert second == 200


def test_scopes_are_counted_separately(no_proxies: None) -> None:
    client = APIClient()
    for _ in range(LIMIT):
        call(client, "place-search")

    assert call(client, "place-search") == 429
    assert call(client, "route-plan") == 200


def test_num_proxies_is_always_configured() -> None:
    # Unset (None), DRF would key throttles on the whole client-supplied X-Forwarded-For.
    assert isinstance(api_settings.NUM_PROXIES, int)
    assert api_settings.NUM_PROXIES >= 0


def test_health_is_never_throttled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(SimpleRateThrottle, "THROTTLE_RATES", {"anon": "1/min"})
    client = APIClient()

    statuses = [client.get(reverse("health")).status_code for _ in range(5)]

    assert statuses == [200] * 5


@pytest.mark.parametrize(
    ("view", "scope"),
    [(RoutePlanView, "route-plan"), (PlaceSearchView, "place-search")],
    ids=["plan", "search"],
)
def test_views_use_their_scope_and_a_configured_rate(
    settings: Settings, view: type[APIView], scope: str
) -> None:
    assert getattr(view, "throttle_scope", None) == scope
    assert ScopedRateThrottle in view.throttle_classes
    assert scope in settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]


@pytest.mark.parametrize(
    ("view", "scope"),
    [(RoutePlanView, "route-plan-daily"), (PlaceSearchView, "place-search-daily")],
    ids=["plan", "search"],
)
def test_views_also_have_a_daily_scope(settings: Settings, view: type[APIView], scope: str) -> None:
    assert getattr(view, "daily_throttle_scope", None) == scope
    assert DailyScopedRateThrottle in view.throttle_classes
    # Defaults are 100 and 300 a day; a local env file may set others, but always per day.
    assert settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"][scope].endswith("/day")


@pytest.mark.parametrize("url_name", ["route-plan", "place-search"])
def test_request_over_the_daily_limit_gets_429_envelope(
    monkeypatch: pytest.MonkeyPatch, url_name: str, no_proxies: None
) -> None:
    set_rates(monkeypatch, per_minute=1000, per_day=LIMIT)
    client = APIClient()
    statuses = [call(client, url_name) for _ in range(LIMIT)]

    response = (
        client.post(reverse(url_name), plan_body(), format="json")
        if url_name == "route-plan"
        else client.get(reverse(url_name), {"q": "Dallas"})
    )

    assert statuses == [200] * LIMIT
    assert response.status_code == 429
    assert response.json()["code"] == "throttled"
    # The wait runs to the end of the day window, not of a minute.
    assert int(response["Retry-After"]) > 60


@pytest.mark.parametrize("url_name", ["route-plan", "place-search"])
def test_the_per_minute_limit_still_applies_under_the_daily_one(
    monkeypatch: pytest.MonkeyPatch, url_name: str, no_proxies: None
) -> None:
    set_rates(monkeypatch, per_minute=LIMIT, per_day=1000)
    client = APIClient()

    statuses = [call(client, url_name) for _ in range(LIMIT + 1)]

    assert statuses == [200] * LIMIT + [429]


@pytest.mark.parametrize(
    ("num_proxies", "forwarded_for"),
    [(0, "198.51.100.{n}"), (1, "198.51.100.{n}, 203.0.113.7")],
    ids=["no-proxy", "one-proxy"],
)
@pytest.mark.parametrize("url_name", ["route-plan", "place-search"])
def test_changing_x_forwarded_for_does_not_reset_the_daily_count(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    url_name: str,
    num_proxies: int,
    forwarded_for: str,
) -> None:
    set_rates(monkeypatch, per_minute=1000, per_day=LIMIT)
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": num_proxies}
    client = APIClient()

    statuses = [call(client, url_name, forwarded_for.format(n=n)) for n in range(LIMIT + 2)]

    assert statuses == [200] * LIMIT + [429, 429]


def test_a_429_exposes_retry_after_to_an_allowed_cross_origin_frontend(
    settings: Settings, no_proxies: None
) -> None:
    settings.CORS_ALLOWED_ORIGINS = ["https://app.example.test"]
    client = APIClient()
    origin = {"Origin": "https://app.example.test"}
    for _ in range(LIMIT):
        client.get(reverse("place-search"), {"q": "Dallas"}, headers=origin)

    response = client.get(reverse("place-search"), {"q": "Dallas"}, headers=origin)

    assert response.status_code == 429
    assert response["Access-Control-Allow-Origin"] == "https://app.example.test"
    assert "retry-after" in response["Access-Control-Expose-Headers"].lower()
    assert int(response["Retry-After"]) > 0
