import logging
import sys
import traceback
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from django.test import RequestFactory
from django.views.debug import ExceptionReporter, SafeExceptionReporterFilter
from pytest_django import Settings
from rest_framework.test import APIClient

from apps.routing import wiring
from apps.routing.domain.geometry import LatLon
from apps.routing.providers.tomtom import KeyTransport
from apps.routing.providers.tomtom_routing import TomTomRouting
from apps.routing.providers.tomtom_search import TomTomPlaceSearch
from apps.routing.tests.providers.doubles import (
    ScriptedProvider,
    SleepRecorder,
    fixture_text,
    json_reply,
    raw_reply,
)

SENTINEL = "sentinel-key-do-not-log"
NOW = datetime(2030, 1, 15, 14, 0, tzinfo=UTC)
ALL_LOGGERS = ("", "httpx", "httpcore", "apps", "django")


def _route(provider: ScriptedProvider) -> object:
    routing = TomTomRouting(transport=provider.transport, sleep=SleepRecorder(), clock=lambda: NOW)
    return routing.find_routes(
        origin=LatLon(32.7767, -96.797),
        destination=LatLon(41.8781, -87.6298),
        departure=datetime(2030, 1, 15, 15, 0, tzinfo=UTC),
        gross_weight_lb=80_000,
        alternatives=2,
        via=LatLon(35.0, -95.0),
    )


def _search(provider: ScriptedProvider) -> object:
    search = TomTomPlaceSearch(transport=provider.transport, sleep=SleepRecorder())
    return search.search(text="dallas", limit=5)


def _echo(status: int) -> httpx.Response:
    # A hostile or careless reply that quotes the request URL back, key included.
    message = f"Engine error for https://api.tomtom.com/x?key={SENTINEL}"
    return json_reply(
        status, {"detailedError": {"code": "BAD_INPUT", "message": message}, "errorText": message}
    )


SCENARIOS: dict[str, Callable[[str], tuple[httpx.Response | Exception, ...]]] = {
    "success": lambda name: (raw_reply(200, fixture_text(name)),),
    "quota-429": lambda _: (json_reply(429, {}), json_reply(429, {})),
    "server-500": lambda _: (json_reply(500, {}), json_reply(500, {})),
    "read-timeout": lambda _: (httpx.ReadTimeout(f"timed out reading key={SENTINEL}"),),
    "connect-error": lambda _: (httpx.ConnectError("refused"), httpx.ConnectError("refused")),
    "malformed": lambda _: (raw_reply(200, '{"routes": "nope", "results": "nope"}'),),
    "not-json": lambda _: (raw_reply(200, f"<html>{SENTINEL}</html>"),),
    "error-echoing-the-key": lambda _: (_echo(400),),
    "foreign-exception": lambda _: (
        RuntimeError(f"failed GET https://api.tomtom.com/?key={SENTINEL}"),
    ),
}
OPERATIONS: dict[str, tuple[Callable[[ScriptedProvider], object], str]] = {
    "route": (_route, "tomtom/route_two_routes.json"),
    "search": (_search, "tomtom/search_dallas.json"),
}


def _texts_of(error: BaseException) -> list[str]:
    texts = [str(error), repr(error), "".join(traceback.format_exception(error))]
    texts += [str(arg) for arg in error.args]
    return texts


@pytest.mark.parametrize("debug", [False, True], ids=["debug-off", "debug-on"])
@pytest.mark.parametrize("operation", list(OPERATIONS))
@pytest.mark.parametrize("scenario", list(SCENARIOS))
def test_the_key_reaches_the_wire_but_no_log_record_or_raised_error(
    settings: Settings, caplog: pytest.LogCaptureFixture, debug: bool, operation: str, scenario: str
) -> None:
    settings.DEBUG = debug
    settings.TOMTOM_API_KEY = SENTINEL
    for name in ALL_LOGGERS:
        caplog.set_level(logging.DEBUG, logger=name)
    call, fixture = OPERATIONS[operation]
    provider = ScriptedProvider(*SCENARIOS[scenario](fixture))

    raised: BaseException | None = None
    try:
        result = call(provider)
    except Exception as error:
        raised = error
        result = None

    assert provider.requests, "the scenario must reach the transport"
    assert all(r.url.params["key"] == SENTINEL for r in provider.requests)
    assert SENTINEL not in caplog.text
    for record in caplog.records:
        assert SENTINEL not in record.getMessage()
        assert SENTINEL not in repr(record.args)
        assert SENTINEL not in (record.exc_text or "")
        assert record.exc_info is None
    assert SENTINEL not in repr(result)
    if raised is not None:
        assert raised.__cause__ is None
        assert raised.__context__ is None
        for text in _texts_of(raised):
            assert SENTINEL not in text


def test_httpx_own_request_line_carries_no_key_even_at_debug(
    settings: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    settings.TOMTOM_API_KEY = SENTINEL
    caplog.set_level(logging.DEBUG, logger="httpx")
    provider = ScriptedProvider(raw_reply(200, fixture_text("tomtom/search_dallas.json")))

    _search(provider)

    httpx_lines = [r.getMessage() for r in caplog.records if r.name == "httpx"]
    assert len(httpx_lines) == 1
    assert "api.tomtom.com/search/2/search/dallas.json" in httpx_lines[0]
    assert "key=" not in httpx_lines[0]


@pytest.mark.parametrize(
    "url",
    [
        "https://api.tomtom.com:444/search/2/search/x.json",
        "https://user@api.tomtom.com/search/2/search/x.json",
        "https://user:pass@api.tomtom.com/search/2/search/x.json",
        "http://api.tomtom.com/search/2/search/x.json",
        "https://api.tomtom.com.example.test/search/2/search/x.json",
    ],
    ids=["other-port", "user", "user-and-password", "plain-http", "look-alike-host"],
)
def test_the_key_goes_only_to_the_default_https_port_without_user_info(
    settings: Settings, url: str
) -> None:
    settings.TOMTOM_API_KEY = SENTINEL
    provider = ScriptedProvider()
    client = httpx.Client(transport=KeyTransport(provider.transport))

    with pytest.raises(httpx.InvalidURL, match="another host"):
        client.get(url)

    assert provider.requests == []


def test_an_explicit_443_still_gets_the_key(settings: Settings) -> None:
    settings.TOMTOM_API_KEY = SENTINEL
    provider = ScriptedProvider(json_reply(200, {}))
    client = httpx.Client(transport=KeyTransport(provider.transport))

    client.get("https://api.tomtom.com:443/search/2/search/x.json")

    assert provider.last.url.params["key"] == SENTINEL


class _ExplodingTransport(httpx.BaseTransport):
    def handle_request(self, request: httpx.Request) -> httpx.Response:
        raise RuntimeError("inner transport failed")


def test_django_error_reports_mask_the_key_held_by_the_key_transport(settings: Settings) -> None:
    settings.DEBUG = False
    settings.TOMTOM_API_KEY = SENTINEL
    client = httpx.Client(transport=KeyTransport(_ExplodingTransport()))
    try:
        client.get("https://api.tomtom.com/search/2/search/dallas.json")
    except RuntimeError:
        exc_type, exc_value, tb = sys.exc_info()

    report = ExceptionReporter(RequestFactory().get("/x/"), exc_type, exc_value, tb)
    frames = report.get_traceback_data()["frames"]

    (frame,) = [
        f
        for f in frames
        if f["function"] == "handle_request" and f["filename"].endswith("tomtom.py")
    ]
    values = dict(frame["vars"])
    masked = repr(SafeExceptionReporterFilter.cleansed_substitute)
    assert (values["key"], values["keyed"]) == (masked, masked)
    assert all(SENTINEL not in str(value) for value in values.values())


class _ClosableTransport(httpx.BaseTransport):
    def __init__(self) -> None:
        self.closed = False

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        raise AssertionError("not used")

    def close(self) -> None:
        self.closed = True


def test_closing_a_client_closes_the_transport_inside_the_key_transport() -> None:
    inner = _ClosableTransport()

    httpx.Client(transport=KeyTransport(inner)).close()

    assert inner.closed


@pytest.mark.parametrize("debug", [False, True], ids=["debug-off", "debug-on"])
def test_a_router_timeout_answers_504_without_the_key_anywhere(
    settings: Settings,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
    debug: bool,
) -> None:
    settings.DEBUG = debug
    settings.TOMTOM_API_KEY = SENTINEL
    for name in ALL_LOGGERS:
        caplog.set_level(logging.DEBUG, logger=name)
    provider = ScriptedProvider(httpx.ReadTimeout(f"timed out reading key={SENTINEL}"))
    adapter = TomTomRouting(transport=provider.transport, sleep=SleepRecorder())
    monkeypatch.setattr(wiring, "routing_provider", lambda: adapter)
    departure = datetime.now(UTC).replace(microsecond=0) + timedelta(hours=1)
    body = {
        "origin": {"lat": 41.87811, "lon": -87.6298},
        "destination": {"lat": 38.627, "lon": -90.1994},
        "departure_time": departure.isoformat(),
        "load_weight_lb": 42_000,
        "checkpoint_interval_miles": 25,
    }

    response = APIClient().post("/api/v1/routes/plan/", body, format="json")

    assert response.status_code == 504
    assert provider.requests[0].url.params["key"] == SENTINEL
    assert SENTINEL not in response.content.decode()
    assert SENTINEL not in caplog.text
