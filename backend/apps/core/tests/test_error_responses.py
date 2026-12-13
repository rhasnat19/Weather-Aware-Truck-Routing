import json
from collections.abc import Callable

import pytest
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.http.response import HttpResponseBase
from django.test import Client, RequestFactory
from pytest_django import Settings
from rest_framework.test import APIClient

from apps.core.serializers import ErrorSerializer
from apps.core.views import bad_request, page_not_found, permission_denied, server_error

ENVELOPE_KEYS = {"code", "message", "fields"}


@pytest.fixture(params=[False, True], ids=["debug-off", "debug-on"])
def debug(request: pytest.FixtureRequest, settings: Settings) -> bool:
    settings.DEBUG = request.param
    return bool(request.param)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/v1/does-not-exist/"),
        ("post", "/api/v1/does-not-exist/"),
        ("options", "/api/v1/does-not-exist/"),
        ("get", "/api/v2/routes/plan/"),
        ("get", "/api/v1/health"),
        ("get", "/api"),
    ],
    ids=["get", "post", "options", "unknown-version", "missing-slash", "bare-api"],
)
def test_unknown_api_url_gets_json_404_envelope(debug: bool, method: str, path: str) -> None:
    response = getattr(APIClient(), method)(path)

    assert response.status_code == 404
    assert response["Content-Type"] == "application/json"
    assert response.json() == {
        "code": "not_found",
        "message": "Nothing exists at this address.",
        "fields": {},
    }


def test_unknown_non_api_url_gets_json_404_envelope_with_debug_off() -> None:
    response = Client().get("/nowhere/")

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_disallowed_host_gets_json_400_envelope_with_debug_off() -> None:
    response = Client().get("/api/v1/health/", headers={"host": "attacker.example"})

    assert response.status_code == 400
    assert response.json() == {
        "code": "bad_request",
        "message": "The request could not be understood.",
        "fields": {},
    }


def test_crash_outside_drf_gets_json_500_envelope_with_debug_off(settings: Settings) -> None:
    settings.ROOT_URLCONF = "apps.core.tests.urls_raising"

    response = Client(raise_request_exception=False).get("/explode/")

    assert response.status_code == 500
    assert response.json()["code"] == "server_error"
    assert "sentinel" not in response.content.decode()


@pytest.mark.parametrize(
    ("handler_call", "status", "code"),
    [
        (lambda request: bad_request(request, ValueError("x")), 400, "bad_request"),
        (lambda request: permission_denied(request, PermissionDenied()), 403, "permission_denied"),
        (lambda request: page_not_found(request, Http404()), 404, "not_found"),
        (server_error, 500, "server_error"),
    ],
    ids=["400", "403", "404", "500"],
)
def test_django_handlers_return_the_envelope(
    handler_call: Callable[[HttpRequest], JsonResponse], status: int, code: str
) -> None:
    request = RequestFactory().get("/anything/")

    response = handler_call(request)

    assert response.status_code == status
    assert response["Content-Type"] == "application/json"
    body = json.loads(response.content)
    assert set(body) == ENVELOPE_KEYS
    assert body["code"] == code
    assert body["fields"] == {}


def _get(path: str, **headers: str) -> HttpResponseBase:
    return Client().get(path, headers=headers)


def _post(content_type: str, body: str) -> HttpResponseBase:
    return Client().post("/api/v1/routes/plan/", data=body, content_type=content_type)


@pytest.mark.parametrize(
    ("make_request", "status", "code"),
    [
        (lambda: _get("/api/v1/health/", host="attacker.example"), 400, "bad_request"),
        (lambda: _get("/api/v1/nothing-here/"), 404, "not_found"),
        (lambda: Client().delete("/api/v1/routes/plan/"), 405, "method_not_allowed"),
        (lambda: _get("/api/v1/health/", accept="application/xml"), 406, "not_acceptable"),
        (lambda: _post("text/plain", "origin"), 415, "unsupported_media_type"),
        (lambda: _post("application/json", "{"), 400, "parse_error"),
    ],
    ids=["bad-request", "not-found", "method-not-allowed", "not-acceptable", "media-type", "parse"],
)
def test_every_django_and_drf_code_in_the_help_text_is_reachable(
    make_request: Callable[[], HttpResponseBase], status: int, code: str
) -> None:
    response = make_request()

    assert isinstance(response, HttpResponse)
    assert response.status_code == status
    assert json.loads(response.content)["code"] == code
    assert code in str(ErrorSerializer().fields["code"].help_text)
