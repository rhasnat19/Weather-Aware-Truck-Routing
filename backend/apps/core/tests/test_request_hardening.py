import io
import json
import logging
from collections.abc import Iterator
from datetime import UTC, timedelta

import pytest
from django.core.exceptions import SuspiciousOperation
from django.http import Http404, HttpResponse
from django.test import Client, RequestFactory
from django.utils import timezone
from pytest_django import Settings
from rest_framework.test import APIClient

from apps.core.logging import RedactingFormatter
from apps.core.middleware import ApiServerErrorMiddleware
from apps.routing import services
from apps.routing.tests.sample_plans import plan_recommended

ENVELOPE_500 = {
    "code": "server_error",
    "message": "Something went wrong on our side. Try again in a minute.",
    "fields": {},
}


@pytest.fixture(params=[False, True], ids=["debug-off", "debug-on"])
def debug(request: pytest.FixtureRequest, settings: Settings) -> bool:
    settings.DEBUG = request.param
    return bool(request.param)


@pytest.fixture
def console() -> Iterator[io.StringIO]:
    """The root handler built from settings.LOGGING, writing to a buffer for the test."""
    (handler,) = [
        h
        for h in logging.getLogger().handlers
        if isinstance(h, logging.StreamHandler) and isinstance(h.formatter, RedactingFormatter)
    ]
    stream = io.StringIO()
    previous = handler.setStream(stream)
    yield stream
    handler.setStream(previous)


# Nesting past the JSON decoder's limit is a parse error, not a 500


def test_a_body_nested_past_the_recursion_limit_is_a_400_parse_error(
    debug: bool, caplog: pytest.LogCaptureFixture
) -> None:
    # Past the JSON decoder's nesting limit (10,000 on Python 3.13), still under the 32 KiB cap.
    depth = 16_000

    response = APIClient(raise_request_exception=False).post(
        "/api/v1/routes/plan/", data="[" * depth + "]" * depth, content_type="application/json"
    )

    assert response.status_code == 400
    assert response.json() == {
        "code": "parse_error",
        "message": "The request body is not valid JSON.",
        "fields": {},
    }
    assert "RecursionError" not in caplog.text
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]


def test_ordinary_nesting_still_parses_into_field_errors() -> None:
    response = APIClient().post(
        "/api/v1/routes/plan/", data='{"origin": [[[[1]]]]}', content_type="application/json"
    )

    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"


# An API response that fails while rendering still gets the JSON envelope


def test_an_api_response_that_cannot_render_answers_the_json_envelope(
    settings: Settings, debug: bool, console: io.StringIO
) -> None:
    settings.ROOT_URLCONF = "apps.core.tests.urls_raising"

    response = Client(raise_request_exception=False).get("/api/v1/unrenderable/")

    body = response.content.decode()
    assert response.status_code == 500
    assert response["Content-Type"] == "application/json"
    assert response.json() == ENVELOPE_500
    assert "<html" not in body.lower()
    assert console.getvalue().count("Traceback (most recent call last)") == 1
    assert "sentinel-key-do-not-log" not in body


def test_paths_outside_the_api_keep_django_behaviour() -> None:
    middleware = ApiServerErrorMiddleware(lambda request: HttpResponse())

    assert middleware.process_exception(RequestFactory().get("/admin/x/"), ValueError("x")) is None


@pytest.mark.parametrize(
    "exception",
    [Http404("x"), SuspiciousOperation("x")],
    ids=["not-found", "suspicious"],
)
def test_errors_django_answers_itself_are_left_to_it(exception: Exception) -> None:
    middleware = ApiServerErrorMiddleware(lambda request: HttpResponse())

    assert middleware.process_exception(RequestFactory().get("/api/v1/x/"), exception) is None


# A bad Host header is answered without a logged traceback


def test_a_disallowed_host_is_answered_400_and_not_logged(
    console: io.StringIO, capsys: pytest.CaptureFixture[str]
) -> None:
    response = Client().get("/api/v1/health/", headers={"host": "attacker.example"})

    assert response.status_code == 400
    assert response.json()["code"] == "bad_request"
    assert "DisallowedHost" not in console.getvalue()
    assert "Invalid HTTP_HOST" not in console.getvalue()
    assert "Invalid HTTP_HOST" not in capsys.readouterr().err
    security = logging.getLogger("django.security.DisallowedHost")
    assert security.propagate is False
    # pytest adds its own capture handlers here; the project configures only the null one.
    assert any(type(h) is logging.NullHandler for h in security.handlers)


# Request bodies are capped at 32 KiB


@pytest.mark.parametrize(("extra", "status"), [(0, 200), (1, 400)], ids=["at-cap", "one-over"])
def test_plan_bodies_are_capped_at_32_kb(
    monkeypatch: pytest.MonkeyPatch, debug: bool, extra: int, status: int
) -> None:
    monkeypatch.setattr(services, "plan_routes", lambda **kwargs: plan_recommended())
    departure = timezone.now().astimezone(UTC).replace(microsecond=0) + timedelta(hours=1)
    plan = {
        "origin": {"lat": 41.87811, "lon": -87.6298},
        "destination": {"lat": 38.627, "lon": -90.1994},
        "departure_time": departure.isoformat(),
        "load_weight_lb": 42_000,
        "checkpoint_interval_miles": 25,
    }
    text = json.dumps(plan).encode()
    body = text + b" " * (32 * 1024 - len(text) + extra)

    response = APIClient().post("/api/v1/routes/plan/", data=body, content_type="application/json")

    assert response.status_code == status
    assert response["Content-Type"] == "application/json"
    if status == 400:
        assert response.json() == {
            "code": "bad_request",
            "message": "The request could not be understood.",
            "fields": {},
        }
