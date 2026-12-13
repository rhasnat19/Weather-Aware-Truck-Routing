import copy
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone

import httpx
import pytest
from pytest_django import Settings

from apps.routing.domain.geometry import LatLon
from apps.routing.exceptions import (
    NoRouteFoundError,
    ProviderBadResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from apps.routing.providers import http as provider_http
from apps.routing.providers import tomtom_routing
from apps.routing.providers.base import ProviderRoute
from apps.routing.providers.tomtom import KeyTransport, tomtom_client
from apps.routing.providers.tomtom_routing import (
    MAX_ROUTE_M,
    MAX_TRAVEL_S,
    TomTomRouting,
)
from apps.routing.tests.providers.doubles import (
    BlockingProvider,
    BusyPool,
    ScriptedProvider,
    SleepRecorder,
    fixture_json,
    fixture_text,
    json_reply,
    path_without_query,
    raw_reply,
)

ORIGIN = LatLon(32.7767, -96.797)
DESTINATION = LatLon(41.8781, -87.6298)
NOW = datetime(2030, 1, 15, 14, 0, tzinfo=UTC)
DEPARTURE = datetime(2030, 1, 15, 15, 0, tzinfo=UTC)
TWO_ROUTES = "tomtom/route_two_routes.json"
TWO_LEGS = "tomtom/route_two_legs.json"


def _find(
    provider: ScriptedProvider,
    *,
    origin: LatLon = ORIGIN,
    departure: datetime = DEPARTURE,
    gross_weight_lb: int = 80_000,
    alternatives: int = 2,
    via: LatLon | None = None,
    sleep: SleepRecorder | None = None,
) -> tuple[ProviderRoute, ...]:
    routing = TomTomRouting(
        transport=provider.transport, sleep=sleep or SleepRecorder(), clock=lambda: NOW
    )
    return routing.find_routes(
        origin=origin,
        destination=DESTINATION,
        departure=departure,
        gross_weight_lb=gross_weight_lb,
        alternatives=alternatives,
        via=via,
    )


def _ok(body: object) -> ScriptedProvider:
    return ScriptedProvider(json_reply(200, body))


def _with_route(
    change: dict[str, object], name: str = TWO_ROUTES
) -> dict[str, list[dict[str, object]]]:
    body = copy.deepcopy(fixture_json(name))
    assert isinstance(body, dict)
    body["routes"][0].update(change)
    return body


def _progress(*entries: tuple[object, object]) -> dict[str, object]:
    return {"progress": [{"pointIndex": i, "travelTimeInSeconds": t} for i, t in entries]}


# Request shape


def test_request_goes_to_the_calculate_route_path_with_plain_origin_and_destination() -> None:
    provider = _ok(fixture_json(TWO_ROUTES))

    _find(provider)

    assert provider.last.url.scheme == "https"
    assert provider.last.url.host == "api.tomtom.com"
    assert path_without_query(provider.last) == (
        b"/routing/1/calculateRoute/32.776700,-96.797000:41.878100,-87.629800/json"
    )


def test_request_describes_the_truck_in_kilograms_and_meters_rounded_up() -> None:
    provider = _ok(fixture_json(TWO_ROUTES))

    _find(provider)

    params = provider.last.url.params
    # 80,000 lb is 36,287.4 kg; 13 ft 6 in, 8 ft 6 in and 73 ft are 4.1148, 2.5908 and 22.2504 m.
    assert params["vehicleWeight"] == "36288"
    assert (params["vehicleHeight"], params["vehicleWidth"], params["vehicleLength"]) == (
        "4.12",
        "2.60",
        "22.26",
    )
    assert params["travelMode"] == "truck"
    assert params["vehicleCommercial"] == "true"


def test_request_sends_the_largest_accepted_load_unclamped() -> None:
    provider = _ok(fixture_json(TWO_ROUTES))

    _find(provider, gross_weight_lb=1_035_000)

    assert provider.last.url.params["vehicleWeight"] == "469469"


def test_request_asks_for_alternatives_and_per_point_travel_time() -> None:
    provider = _ok(fixture_json(TWO_ROUTES))

    _find(provider)

    params = provider.last.url.params
    assert params["maxAlternatives"] == "2"
    assert params["routeRepresentation"] == "polyline"
    assert params.get_list("extendedRouteRepresentation") == ["travelTime"]
    assert params["routeType"] == "fastest"
    assert params["traffic"] == "true"


def test_request_sends_the_configured_key_as_the_only_key_parameter() -> None:
    provider = _ok(fixture_json(TWO_ROUTES))

    _find(provider)

    assert provider.last.url.params.get_list("key") == ["test-key-123"]


def test_departure_is_sent_in_utc_with_an_explicit_offset() -> None:
    provider = _ok(fixture_json(TWO_ROUTES))
    chicago_time = DEPARTURE.astimezone(timezone(timedelta(hours=-6)))

    _find(provider, departure=chicago_time)

    assert provider.last.url.params["departAt"] == "2030-01-15T15:00:00+00:00"
    assert b"departAt=2030-01-15T15%3A00%3A00%2B00%3A00" in provider.last.url.raw_path


@pytest.mark.parametrize(
    "departure",
    [NOW - timedelta(minutes=10), NOW, NOW + timedelta(seconds=60)],
    ids=["ten-minutes-ago", "exactly-now", "within-a-minute"],
)
def test_departure_now_or_within_a_minute_is_sent_as_now(departure: datetime) -> None:
    provider = _ok(fixture_json(TWO_ROUTES))

    _find(provider, departure=departure)

    assert provider.last.url.params["departAt"] == "now"


def test_departure_more_than_a_minute_ahead_is_sent_as_a_time() -> None:
    provider = _ok(fixture_json(TWO_ROUTES))

    _find(provider, departure=NOW + timedelta(seconds=61))

    assert provider.last.url.params["departAt"] == "2030-01-15T14:01:01+00:00"


def test_via_point_is_a_circle_waypoint_between_origin_and_destination() -> None:
    provider = _ok(fixture_json(TWO_ROUTES))

    _find(provider, via=LatLon(35.0, -95.0))

    assert path_without_query(provider.last) == (
        b"/routing/1/calculateRoute/32.776700,-96.797000:circle(35.000000,-95.000000,10000)"
        b":41.878100,-87.629800/json"
    )


# Parsing


def test_routes_come_back_in_provider_order_in_miles_and_seconds() -> None:
    routes = _find(_ok(fixture_json(TWO_ROUTES)))

    assert [r.travel_time_s for r in routes] == [1500, 1800]
    assert routes[0].distance_miles == pytest.approx(55_600 / 1609.344)
    assert routes[0].points[0] == LatLon(32.7, -96.8)
    assert len(routes[1].points) == 4


def test_times_between_progress_entries_are_interpolated_along_haversine_distance() -> None:
    routes = _find(_ok(fixture_json(TWO_ROUTES)))

    # Evenly spaced points on one meridian: 0-900 s over three steps, 900-1500 s over two.
    assert routes[0].point_times_s == pytest.approx((0, 300, 600, 900, 1200, 1500))
    assert routes[1].point_times_s == (0, 600, 1300, 1800)


def test_two_legs_with_a_repeated_joint_counted_in_point_index_drop_the_joint() -> None:
    routes = _find(_ok(fixture_json(TWO_LEGS)))

    assert [p.lat for p in routes[0].points] == pytest.approx([32.7, 32.8, 32.9, 33.0, 33.1])
    assert routes[0].point_times_s == pytest.approx((0, 375, 750, 1125, 1500))


def test_two_legs_with_a_repeated_joint_not_counted_in_point_index_drop_the_joint() -> None:
    body = _with_route(_progress((0, 0), (4, 1500)), TWO_LEGS)

    routes = _find(_ok(body))

    assert len(routes[0].points) == 5
    assert routes[0].point_times_s == pytest.approx((0, 375, 750, 1125, 1500))


def test_two_legs_without_a_repeated_joint_keep_every_point() -> None:
    body = _with_route(_progress((0, 0), (4, 1500)), TWO_LEGS)
    legs = body["routes"][0]["legs"]
    assert isinstance(legs, list)
    legs[1]["points"].pop(0)

    routes = _find(_ok(body))

    assert len(routes[0].points) == 5
    assert routes[0].point_times_s == pytest.approx((0, 375, 750, 1125, 1500))


def test_progress_ending_on_neither_point_count_is_a_bad_response() -> None:
    body = _with_route(_progress((0, 0), (7, 1500)), TWO_LEGS)

    with pytest.raises(ProviderBadResponseError, match=r"routes\[0\]\.progress"):
        _find(_ok(body))


@pytest.mark.parametrize(
    ("change", "path"),
    [
        ({"progress": []}, r"progress"),
        ({"progress": None}, r"progress"),
        (_progress((0, 10), (5, 1500)), r"progress"),
        (_progress((0, 0), (3, 900), (3, 950), (5, 1500)), r"progress"),
        (_progress((0, 0), (3, 900), (4, 800), (5, 1500)), r"progress"),
        (_progress((0, 0), (True, 900), (5, 1500)), r"progress\[1\]\.pointIndex"),
        (_progress((0, 0), (3, "900"), (5, 1500)), r"progress\[1\]\.travelTimeInSeconds"),
        (_progress((0, 0), (3, -1), (5, 1500)), r"progress\[1\]\.travelTimeInSeconds"),
        ({"summary": {"lengthInMeters": -1, "travelTimeInSeconds": 1500}}, r"lengthInMeters"),
        ({"summary": {"lengthInMeters": 55600}}, r"travelTimeInSeconds"),
        ({"legs": []}, r"legs"),
        ({"legs": [{"points": [{"latitude": 91, "longitude": 0}]}]}, r"latitude"),
        ({"legs": [{"points": [{"latitude": 32.7, "longitude": "x"}]}]}, r"longitude"),
    ],
    ids=[
        "empty-progress",
        "missing-progress",
        "first-time-not-zero",
        "repeated-index",
        "time-goes-back",
        "bool-index",
        "string-time",
        "negative-time",
        "negative-length",
        "missing-travel-time",
        "no-legs",
        "latitude-out-of-range",
        "longitude-not-a-number",
    ],
)
def test_malformed_routes_are_bad_responses(change: dict[str, object], path: str) -> None:
    with pytest.raises(ProviderBadResponseError, match=path):
        _find(_ok(_with_route(change)))


@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity"])
def test_non_finite_travel_time_is_a_bad_response(token: str) -> None:
    text = json.dumps(fixture_json(TWO_ROUTES)).replace(
        '"travelTimeInSeconds": 900', f'"travelTimeInSeconds": {token}'
    )
    assert token in text

    with pytest.raises(ProviderBadResponseError, match=r"travelTimeInSeconds"):
        _find(ScriptedProvider(raw_reply(200, text)))


@pytest.mark.parametrize(
    ("field", "value"),
    [("lengthInMeters", "9" * 400), ("travelTimeInSeconds", "9" * 400), ("latitude", "9" * 400)],
    ids=["length", "travel-time", "latitude"],
)
def test_an_integer_too_large_for_a_float_is_a_bad_response(field: str, value: str) -> None:
    text = json.dumps(fixture_json(TWO_ROUTES)).replace(
        f'"{field}": ', f'"{field}": {value}, "x": ', 1
    )
    assert value in text

    with pytest.raises(ProviderBadResponseError, match=field):
        _find(ScriptedProvider(raw_reply(200, text)))


def test_a_repeated_point_before_a_progress_entry_never_runs_past_its_time() -> None:
    # Unclamped, t0 + (t1 - t0) here rounds one step above t1 and the times would go back.
    t0, t1 = 152854.00182369276, 756116.2659032528
    points = [{"latitude": lat, "longitude": -96.8} for lat in (32.7, 32.8, 32.9, 32.9)]
    body = _with_route(
        {
            "legs": [{"points": points}],
            "progress": [
                {"pointIndex": 0, "travelTimeInSeconds": 0},
                {"pointIndex": 1, "travelTimeInSeconds": t0},
                {"pointIndex": 3, "travelTimeInSeconds": t1},
            ],
        }
    )

    routes = _find(_ok(body))

    assert routes[0].point_times_s[2:] == (t1, t1)


def test_a_route_the_value_type_refuses_is_a_bad_response(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(**kwargs: object) -> ProviderRoute:
        raise ValueError("point times must start at 0 and never decrease")

    monkeypatch.setattr(tomtom_routing, "ProviderRoute", refuse)

    with pytest.raises(ProviderBadResponseError, match=r"routes\[0\]"):
        _find(_ok(fixture_json(TWO_ROUTES)))


@pytest.mark.parametrize(
    ("summary", "accepted"),
    [
        ({"lengthInMeters": MAX_ROUTE_M, "travelTimeInSeconds": 1500}, True),
        ({"lengthInMeters": MAX_ROUTE_M + 1, "travelTimeInSeconds": 1500}, False),
        ({"lengthInMeters": 55600, "travelTimeInSeconds": MAX_TRAVEL_S}, True),
        ({"lengthInMeters": 55600, "travelTimeInSeconds": MAX_TRAVEL_S + 1}, False),
    ],
    ids=["length-at-ceiling", "length-over", "time-at-ceiling", "time-over"],
)
def test_route_length_and_time_have_a_ceiling(summary: dict[str, float], accepted: bool) -> None:
    provider = _ok(_with_route({"summary": summary}))

    if accepted:
        assert len(_find(provider)) == 2
    else:
        with pytest.raises(ProviderBadResponseError, match="summary"):
            _find(provider)


@pytest.mark.parametrize(
    "body",
    ["not json", "[]", '{"routes": []}', '{"routes": {}}', '{"formatVersion": "0.0.12"}'],
    ids=["not-json", "array", "no-routes", "routes-not-a-list", "routes-missing"],
)
def test_unreadable_200_replies_are_bad_responses(body: str) -> None:
    with pytest.raises(ProviderBadResponseError):
        _find(ScriptedProvider(raw_reply(200, body)))


# Error mapping


def _tomtom_error(code: str) -> dict[str, object]:
    message = f"Engine error while executing route request: {code}"
    return {"formatVersion": "0.0.12", "detailedError": {"code": code, "message": message}}


@pytest.mark.parametrize(
    "code", ["NO_ROUTE_FOUND", "MAP_MATCHING_FAILURE"], ids=["no-route", "unmatched-point"]
)
def test_no_route_codes_on_400_are_no_route_found(code: str) -> None:
    provider = ScriptedProvider(json_reply(400, _tomtom_error(code)))

    with pytest.raises(NoRouteFoundError, match=code):
        _find(provider)

    assert len(provider.requests) == 1


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (400, json.dumps(_tomtom_error("BAD_INPUT"))),
        (400, json.dumps(_tomtom_error("SOMETHING_NEW"))),
        (400, "not json"),
        (404, json.dumps(_tomtom_error("NOT_FOUND"))),
        (414, "{}"),
    ],
    ids=["bad-input", "unknown-code", "400-not-json", "404", "414"],
)
def test_other_client_errors_are_bad_responses_without_retry(status: int, body: str) -> None:
    provider = ScriptedProvider(raw_reply(status, body))

    with pytest.raises(ProviderBadResponseError, match=f"status {status}"):
        _find(provider)

    assert len(provider.requests) == 1


def test_forbidden_is_unavailable_without_retry() -> None:
    provider = ScriptedProvider(json_reply(403, {}))

    with pytest.raises(ProviderUnavailableError, match="status 403"):
        _find(provider)

    assert len(provider.requests) == 1


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504, 596])
def test_quota_and_server_errors_are_unavailable_after_one_retry(status: int) -> None:
    provider = ScriptedProvider(json_reply(status, {}), json_reply(status, {}))
    sleep = SleepRecorder()

    with pytest.raises(ProviderUnavailableError, match=f"status {status}"):
        _find(provider, sleep=sleep)

    assert len(provider.requests) == 2
    assert len(sleep.pauses) == 1
    assert 0.2 <= sleep.pauses[0] <= 0.6


def test_missing_key_is_unavailable_and_sends_nothing(settings: Settings) -> None:
    settings.TOMTOM_API_KEY = ""
    provider = ScriptedProvider()

    with pytest.raises(ProviderUnavailableError, match="no key"):
        _find(provider)

    assert provider.requests == []


# Retry


@pytest.mark.parametrize(
    "first",
    [
        json_reply(429, {}),
        json_reply(503, {}),
        httpx.ConnectError("connection refused"),
        httpx.ConnectTimeout("connect timed out"),
    ],
    ids=["429", "503", "connect-error", "connect-timeout"],
)
def test_one_retry_recovers_from_a_retryable_failure(first: httpx.Response | Exception) -> None:
    provider = ScriptedProvider(first, json_reply(200, fixture_json(TWO_ROUTES)))

    routes = _find(provider)

    assert len(routes) == 2
    assert len(provider.requests) == 2


@pytest.mark.parametrize(
    "failure",
    [httpx.ReadTimeout("read timed out"), httpx.WriteTimeout("write timed out")],
    ids=["read-timeout", "write-timeout"],
)
def test_timeouts_after_connecting_are_not_retried(failure: Exception) -> None:
    provider = ScriptedProvider(failure)

    with pytest.raises(ProviderUnavailableError, match="timeout"):
        _find(provider)

    assert len(provider.requests) == 1


def test_two_connect_errors_give_up_after_the_retry() -> None:
    provider = ScriptedProvider(httpx.ConnectError("refused"), httpx.ConnectError("refused"))

    with pytest.raises(ProviderUnavailableError, match="connect_error"):
        _find(provider)

    assert len(provider.requests) == 2


def test_other_transport_errors_are_unavailable_without_retry() -> None:
    provider = ScriptedProvider(httpx.RemoteProtocolError("peer closed connection"))

    with pytest.raises(ProviderUnavailableError, match="transport_error"):
        _find(provider)

    assert len(provider.requests) == 1


def test_a_first_failure_slower_than_the_retry_window_is_not_retried(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(provider_http, "RETRY_ONLY_WITHIN_S", 0.0)
    provider = ScriptedProvider(json_reply(503, {}), json_reply(200, fixture_json(TWO_ROUTES)))

    with pytest.raises(ProviderUnavailableError, match="status 503"):
        _find(provider)

    assert len(provider.requests) == 1


# Input checks: programming errors, raised before any request


@pytest.mark.parametrize(
    ("call", "message"),
    [
        (lambda p: _find(p, alternatives=6), "alternatives"),
        (lambda p: _find(p, alternatives=-1), "alternatives"),
        (lambda p: _find(p, gross_weight_lb=0), "gross weight"),
        (lambda p: _find(p, departure=datetime(2030, 1, 15, 15, 0)), "timezone-aware"),
        (lambda p: _find(p, origin=LatLon(float("nan"), 0)), "coordinates"),
        (lambda p: _find(p, via=LatLon(0, 181)), "coordinates"),
    ],
    ids=["too-many-alternatives", "negative-alternatives", "zero-weight", "naive", "nan", "via"],
)
def test_invalid_arguments_raise_before_any_request(
    call: Callable[[ScriptedProvider], object], message: str
) -> None:
    provider = ScriptedProvider()

    with pytest.raises(ValueError, match=message):
        call(provider)

    assert provider.requests == []


def test_adapters_without_a_transport_share_one_tomtom_client() -> None:
    assert tomtom_client(None) is tomtom_client(None)
    assert tomtom_client(ScriptedProvider().transport) is not tomtom_client(None)


@pytest.mark.parametrize("via", [None, LatLon(35.0, -95.0)], ids=["first-call", "detour"])
def test_routing_may_read_for_the_whole_15_s_call_and_connects_for_3_s(via: LatLon | None) -> None:
    provider = _ok(fixture_json(TWO_ROUTES))

    _find(provider, via=via)

    timeouts = provider.last.extensions["timeout"]
    assert timeouts["read"] == pytest.approx(15.0, abs=0.5)
    assert timeouts["connect"] == 3.0


def test_a_read_timeout_is_a_provider_timeout() -> None:
    provider = ScriptedProvider(httpx.ReadTimeout("read timed out"))

    with pytest.raises(ProviderTimeoutError, match="tomtom route: timeout"):
        _find(provider)


def test_a_started_call_that_reaches_its_cap_is_a_provider_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(provider_http, "MAX_CALL_S", 0.2)
    blocking = BlockingProvider()
    routing = TomTomRouting(transport=blocking.transport, sleep=SleepRecorder(), clock=lambda: NOW)

    try:
        with pytest.raises(ProviderTimeoutError, match="tomtom route: too_slow"):
            routing.find_routes(
                origin=ORIGIN,
                destination=DESTINATION,
                departure=DEPARTURE,
                gross_weight_lb=80_000,
                alternatives=2,
            )
    finally:
        blocking.release.set()

    assert len(blocking.requests) == 1


def test_a_call_that_never_left_the_queue_is_unavailable_not_a_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    busy = BusyPool()
    monkeypatch.setattr(provider_http, "_attempt_pool", lambda: busy.pool)
    monkeypatch.setattr(provider_http, "MAX_CALL_S", 0.05)
    provider = ScriptedProvider()

    try:
        with pytest.raises(ProviderUnavailableError, match="not_started") as caught:
            _find(provider)
    finally:
        busy.close()

    assert not isinstance(caught.value, ProviderTimeoutError)
    assert provider.requests == []


@pytest.mark.parametrize(
    "script",
    [
        (httpx.ConnectError("refused"), httpx.ConnectError("refused")),
        (json_reply(429, {}), json_reply(429, {})),
        (json_reply(503, {}), json_reply(503, {})),
    ],
    ids=["connect-error", "quota", "server-error"],
)
def test_other_unavailable_outcomes_are_not_timeouts(
    script: tuple[httpx.Response | Exception, ...],
) -> None:
    with pytest.raises(ProviderUnavailableError) as caught:
        _find(ScriptedProvider(*script))

    assert not isinstance(caught.value, ProviderTimeoutError)


def test_key_transport_refuses_any_other_host() -> None:
    provider = ScriptedProvider()
    client = httpx.Client(transport=KeyTransport(provider.transport))

    with pytest.raises(httpx.InvalidURL, match="another host"):
        client.get("https://example.org/routing")

    assert provider.requests == []


@pytest.mark.parametrize(("extra", "accepted"), [(0, True), (1, False)], ids=["at-cap", "one-over"])
def test_the_reply_cap_is_32_mib(extra: int, accepted: bool) -> None:
    text = fixture_text(TWO_ROUTES).encode()
    body = text + b" " * (32 * 1024 * 1024 - len(text) + extra)
    provider = ScriptedProvider(httpx.Response(200, content=body))

    if accepted:
        assert len(_find(provider)) == 2
    else:
        with pytest.raises(ProviderBadResponseError, match="too_large"):
            _find(provider)
