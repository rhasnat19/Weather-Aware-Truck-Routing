"""A router that does not answer in time is routing_timeout (504), on the plan's first call only."""

from collections.abc import Callable
from datetime import UTC, timedelta

import httpx
import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.routing import wiring
from apps.routing.domain.plan import RecommendationStatus
from apps.routing.exceptions import (
    ProviderTimeoutError,
    ProviderUnavailableError,
    RoutingTimeoutError,
)
from apps.routing.providers import http as provider_http
from apps.routing.providers.tomtom_routing import TomTomRouting
from apps.routing.tests.fakes import (
    CHICAGO,
    ST_LOUIS,
    TEN_DAYS_OUT,
    FakeRouting,
    Fakes,
    FakeWeather,
    chicago_routes,
    plan_with,
)
from apps.routing.tests.providers.doubles import (
    BlockingProvider,
    BusyPool,
    ScriptedProvider,
    SleepRecorder,
    json_reply,
)

TIMEOUT_ENVELOPE = {
    "code": "routing_timeout",
    "message": (
        "The routes for this trip took too long to work out. A shorter trip, or a nearby start "
        "or end point, may work."
    ),
    "fields": {},
}

type Install = Callable[..., ScriptedProvider]


def fakes_with(routing: FakeRouting) -> Fakes:
    return Fakes(routing=routing, weather=FakeWeather(last_hour=TEN_DAYS_OUT))


# Service


def test_a_first_routing_call_that_times_out_is_a_routing_timeout() -> None:
    fakes = fakes_with(FakeRouting(chicago_routes(), error=ProviderTimeoutError("route: timeout")))

    with pytest.raises(RoutingTimeoutError, match="no answer within the call limit") as caught:
        plan_with(fakes)

    assert caught.value.__context__ is None
    assert fakes.weather.calls == []


def test_a_first_routing_call_that_is_down_stays_provider_unavailable() -> None:
    fakes = fakes_with(FakeRouting(chicago_routes(), error=ProviderUnavailableError("route: 503")))

    with pytest.raises(ProviderUnavailableError) as caught:
        plan_with(fakes)

    assert caught.value.code == "provider_unavailable"


def test_a_detour_that_times_out_is_skipped() -> None:
    routing = FakeRouting(chicago_routes(1), detour_error=ProviderTimeoutError("route: timeout"))

    plan = plan_with(fakes_with(routing))

    assert len(plan.routes) == 1
    assert len(routing.calls) == 3


def test_weather_batches_that_time_out_leave_a_provisional_plan() -> None:
    weather = FakeWeather(
        last_hour=TEN_DAYS_OUT,
        max_places_per_request=1,
        fail_batch=lambda batch: batch[0].lat < 40.0,
        failure=lambda: ProviderTimeoutError("open-meteo forecast: timeout"),
    )

    plan = plan_with(Fakes(routing=FakeRouting(chicago_routes()), weather=weather))

    best = next(route for route in plan.routes if route.rank == 1)
    assert weather.failed
    assert best.miles_by_level.unknown > 0
    assert plan.recommendation.status is RecommendationStatus.PROVISIONAL


def test_weather_that_times_out_everywhere_is_unavailable_never_a_routing_timeout() -> None:
    weather = FakeWeather(
        last_hour=TEN_DAYS_OUT,
        fail_batch=lambda batch: True,
        failure=lambda: ProviderTimeoutError("open-meteo forecast: timeout"),
    )

    with pytest.raises(ProviderUnavailableError) as caught:
        plan_with(Fakes(routing=FakeRouting(chicago_routes()), weather=weather))

    assert type(caught.value) is ProviderUnavailableError
    assert caught.value.code == "provider_unavailable"


# Endpoint, through the real adapter over a mock transport


def plan_body() -> dict[str, object]:
    departure = timezone.now().astimezone(UTC).replace(microsecond=0) + timedelta(hours=1)
    return {
        "origin": {"lat": CHICAGO.lat, "lon": CHICAGO.lon},
        "destination": {"lat": ST_LOUIS.lat, "lon": ST_LOUIS.lon},
        "departure_time": departure.isoformat(),
        "load_weight_lb": 42_000,
        "checkpoint_interval_miles": 25,
    }


@pytest.fixture
def router(monkeypatch: pytest.MonkeyPatch) -> Install:
    def install(*script: httpx.Response | Exception) -> ScriptedProvider:
        provider = ScriptedProvider(*script)
        adapter = TomTomRouting(transport=provider.transport, sleep=SleepRecorder())
        monkeypatch.setattr(wiring, "routing_provider", lambda: adapter)
        return provider

    return install


def test_a_router_read_timeout_answers_504_routing_timeout(router: Install) -> None:
    provider = router(httpx.ReadTimeout("timed out"))

    response = APIClient().post(reverse("route-plan"), plan_body(), format="json")

    assert response.status_code == 504
    assert response.json() == TIMEOUT_ENVELOPE
    assert "Retry-After" not in response
    assert len(provider.requests) == 1


def test_a_router_call_that_reaches_its_cap_answers_504_routing_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(provider_http, "MAX_CALL_S", 0.2)
    blocking = BlockingProvider()
    adapter = TomTomRouting(transport=blocking.transport, sleep=SleepRecorder())
    monkeypatch.setattr(wiring, "routing_provider", lambda: adapter)

    try:
        response = APIClient().post(reverse("route-plan"), plan_body(), format="json")
    finally:
        blocking.release.set()

    assert response.status_code == 504
    assert response.json() == TIMEOUT_ENVELOPE
    assert len(blocking.requests) == 1


def test_a_router_attempt_that_never_started_answers_503_not_504(
    router: Install, monkeypatch: pytest.MonkeyPatch
) -> None:
    busy = BusyPool()
    monkeypatch.setattr(provider_http, "_attempt_pool", lambda: busy.pool)
    monkeypatch.setattr(provider_http, "MAX_CALL_S", 0.05)
    provider = router()

    try:
        response = APIClient().post(reverse("route-plan"), plan_body(), format="json")
    finally:
        busy.close()

    assert response.status_code == 503
    assert response.json()["code"] == "provider_unavailable"
    assert provider.requests == []


@pytest.mark.parametrize(
    "script",
    [
        (httpx.ConnectError("refused"), httpx.ConnectError("refused")),
        (json_reply(429, {}), json_reply(429, {})),
        (json_reply(500, {}), json_reply(503, {})),
        (json_reply(403, {}),),
    ],
    ids=["connect-error", "quota", "server-error", "forbidden"],
)
def test_other_router_failures_still_answer_503_provider_unavailable(
    router: Install, script: tuple[httpx.Response | Exception, ...]
) -> None:
    router(*script)

    response = APIClient().post(reverse("route-plan"), plan_body(), format="json")

    assert response.status_code == 503
    assert response.json()["code"] == "provider_unavailable"
