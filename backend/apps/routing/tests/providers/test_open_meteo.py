import copy
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from pytest_django import Settings

from apps.routing.domain.geometry import LatLon
from apps.routing.exceptions import ProviderBadResponseError, ProviderUnavailableError
from apps.routing.providers import open_meteo
from apps.routing.providers.base import HourlyForecast
from apps.routing.providers.open_meteo import OpenMeteoForecast
from apps.routing.tests.providers.doubles import (
    ScriptedProvider,
    SleepRecorder,
    fixture_json,
    fixture_text,
    json_reply,
    raw_reply,
)

THREE = "open_meteo/forecast_three_places.json"
ONE = "open_meteo/forecast_one_place.json"
HORIZON_400 = "open_meteo/error_400_end_hour_out_of_range.json"
DALLAS, CHICAGO, DULUTH = (
    LatLon(32.7767, -96.797),
    LatLon(41.8781, -87.6298),
    LatLon(46.7867, -92.1005),
)
DENVER = LatLon(39.7392, -104.9903)
# The fixtures cover 2026-12-12 23:00 to 2026-12-13 02:00 UTC.
START = datetime(2026, 12, 12, 23, 0, tzinfo=UTC)
NOW = datetime(2026, 12, 12, 23, 12, tzinfo=UTC)
FIRST_STAMP = 1797116400


def _forecast(
    provider: ScriptedProvider,
    places: list[LatLon],
    *,
    start: datetime = START,
    hours: int = 4,
    now: datetime = NOW,
) -> tuple[HourlyForecast | None, ...]:
    weather = OpenMeteoForecast(
        transport=provider.transport, sleep=SleepRecorder(), clock=lambda: now
    )
    return weather.hourly(places=places, start=start, hours=hours)


def _denver(change: Callable[[dict[str, dict[str, object]]], None]) -> dict[str, dict[str, object]]:
    body = copy.deepcopy(fixture_json(ONE))
    assert isinstance(body, dict)
    change(body)
    return body


def _only(forecasts: tuple[HourlyForecast | None, ...]) -> HourlyForecast:
    (forecast,) = forecasts
    assert forecast is not None
    return forecast


# Request shape


def test_request_asks_for_the_five_variables_in_mph_and_inches_for_the_window() -> None:
    provider = ScriptedProvider(raw_reply(200, fixture_text(THREE)))

    _forecast(provider, [DALLAS, CHICAGO, DULUTH])

    request = provider.last
    assert str(request.url).startswith("https://api.open-meteo.com/v1/forecast?")
    params = request.url.params
    assert params["latitude"] == "32.7767,41.8781,46.7867"
    assert params["longitude"] == "-96.7970,-87.6298,-92.1005"
    assert params["hourly"] == "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall"
    assert (params["wind_speed_unit"], params["precipitation_unit"]) == ("mph", "inch")
    assert (params["timezone"], params["timeformat"]) == ("GMT", "unixtime")
    assert (params["start_hour"], params["end_hour"]) == ("2026-12-12T23:00", "2026-12-13T02:00")
    assert "key" not in params


def test_a_relay_address_moves_the_request_but_keeps_its_query(settings: Settings) -> None:
    provider = ScriptedProvider(
        raw_reply(200, fixture_text(THREE)), raw_reply(200, fixture_text(THREE))
    )
    weather = OpenMeteoForecast(
        transport=provider.transport, sleep=SleepRecorder(), clock=lambda: NOW
    )
    weather.hourly(places=[DALLAS, CHICAGO, DULUTH], start=START, hours=4)
    settings.OPEN_METEO_FORECAST_URL = "https://relay.example/v1/forecast"

    weather.hourly(places=[DALLAS, CHICAGO, DULUTH], start=START, hours=4)

    direct, relayed = provider.requests
    assert (direct.url.scheme, direct.url.host, direct.url.path) == (
        "https",
        "api.open-meteo.com",
        "/v1/forecast",
    )
    assert (relayed.url.scheme, relayed.url.host, relayed.url.path) == (
        "https",
        "relay.example",
        "/v1/forecast",
    )
    assert relayed.url.query == direct.url.query


def test_weather_reads_for_10_s_and_connects_for_3_s() -> None:
    provider = ScriptedProvider(raw_reply(200, fixture_text(ONE)))

    _forecast(provider, [DENVER])

    timeouts = provider.last.extensions["timeout"]
    assert (timeouts["read"], timeouts["connect"]) == (10.0, 3.0)


def test_coordinates_are_written_with_four_fixed_decimals() -> None:
    provider = ScriptedProvider(raw_reply(200, fixture_text(ONE)))

    _forecast(provider, [LatLon(39.7, -105.0)])

    assert provider.last.url.params["latitude"] == "39.7000"
    assert provider.last.url.params["longitude"] == "-105.0000"


# Parsing


def test_many_places_map_to_the_request_order() -> None:
    forecasts = _forecast(
        ScriptedProvider(raw_reply(200, fixture_text(THREE))), [DALLAS, CHICAGO, DULUTH]
    )

    dallas, chicago, duluth = forecasts
    assert dallas is not None
    assert chicago is not None
    assert duluth is not None
    assert dallas.wind_mph == (5.6, 9.2, 8.9, 7.3)
    assert chicago.gust_mph == (42.1, 42.7, 41.6, 37.4)
    assert duluth.snow_in_hr == (0.386, 0.11, 0.0, 0.0)
    assert dallas.start == START


def test_results_are_mapped_by_position_not_by_the_returned_coordinates() -> None:
    body = copy.deepcopy(fixture_json(THREE))
    assert isinstance(body, list)
    body[0]["latitude"], body[2]["latitude"] = body[2]["latitude"], body[0]["latitude"]
    body[0]["longitude"], body[2]["longitude"] = body[2]["longitude"], body[0]["longitude"]

    forecasts = _forecast(ScriptedProvider(json_reply(200, body)), [DALLAS, CHICAGO, DULUTH])

    assert forecasts[0] is not None
    assert forecasts[0].wind_mph[0] == 5.6
    assert forecasts[2] is not None
    assert forecasts[2].snow_in_hr[0] == 0.386


def test_one_place_reply_is_an_object() -> None:
    forecast = _only(_forecast(ScriptedProvider(raw_reply(200, fixture_text(ONE))), [DENVER]))

    assert forecast.wind_mph == (10.6, 10.1, 1.7, 4.2)
    assert forecast.gust_mph == (17.0, 18.8, 7.4, 10.5)
    assert forecast.rain_in_hr == (0.0, 0.0, 0.0, 0.0)


def test_one_place_reply_as_a_one_item_array_is_accepted() -> None:
    body = [fixture_json(ONE)]

    assert _only(_forecast(ScriptedProvider(json_reply(200, body)), [DENVER])).hours == 4


@pytest.mark.parametrize(
    "body",
    ["not json", "{}", "[]", json.dumps([fixture_json(ONE)] * 2)],
    ids=["not-json", "object-for-three", "empty-array", "two-for-three"],
)
def test_a_reply_that_does_not_match_the_place_count_is_a_bad_response(body: str) -> None:
    with pytest.raises(ProviderBadResponseError):
        _forecast(ScriptedProvider(raw_reply(200, body)), [DALLAS, CHICAGO, DULUTH])


def test_rain_is_rain_plus_showers() -> None:
    def wet(body: dict[str, dict[str, object]]) -> None:
        body["hourly"]["rain"] = [0.07, 0.1, 0.0, 0.2]
        body["hourly"]["showers"] = [0.03, 0.15, 0.25, 0.1]

    forecast = _only(_forecast(ScriptedProvider(json_reply(200, _denver(wet))), [DENVER]))

    # Rounded to 4 decimals, so 0.07 + 0.03 is exactly the 0.10 band edge and 0.2 + 0.1 is 0.3.
    assert forecast.rain_in_hr == (0.1, 0.25, 0.25, 0.3)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("null", None),
        ("NaN", None),
        ("Infinity", None),
        ("-0.5", None),
        ("true", None),
        ('"12"', None),
        ("300.0", 300.0),
        ("300.1", None),
        ("0", 0.0),
        ("9" * 400, None),
    ],
    ids=[
        "null",
        "nan",
        "infinity",
        "negative",
        "bool",
        "string",
        "ceiling",
        "over-ceiling",
        "zero",
        "too-large-for-a-float",
    ],
)
def test_unusable_wind_values_become_none_never_zero(value: str, expected: float | None) -> None:
    text = fixture_text(ONE).replace('"wind_speed_10m":[10.6,', f'"wind_speed_10m":[{value},')
    assert value in text

    forecast = _only(_forecast(ScriptedProvider(raw_reply(200, text)), [DENVER]))

    assert forecast.wind_mph[0] == expected
    assert forecast.wind_mph[1:] == (10.1, 1.7, 4.2)


def test_gusts_may_be_missing_on_their_own() -> None:
    def no_gusts(body: dict[str, dict[str, object]]) -> None:
        body["hourly"]["wind_gusts_10m"] = [None, 18.8, None, None]

    forecast = _only(_forecast(ScriptedProvider(json_reply(200, _denver(no_gusts))), [DENVER]))

    assert forecast.gust_mph == (None, 18.8, None, None)
    assert forecast.wind_mph == (10.6, 10.1, 1.7, 4.2)


def test_missing_showers_leave_rain_unknown() -> None:
    def no_showers(body: dict[str, dict[str, object]]) -> None:
        body["hourly"]["showers"] = [0.0, None, 0.0, 0.0]

    forecast = _only(_forecast(ScriptedProvider(json_reply(200, _denver(no_showers))), [DENVER]))

    assert forecast.rain_in_hr == (0.0, None, 0.0, 0.0)


def test_gusts_absent_from_the_reply_are_all_none_and_the_forecast_stands() -> None:
    def no_gusts(body: dict[str, dict[str, object]]) -> None:
        del body["hourly"]["wind_gusts_10m"]

    forecast = _only(_forecast(ScriptedProvider(json_reply(200, _denver(no_gusts))), [DENVER]))

    assert forecast.gust_mph == (None, None, None, None)
    assert forecast.wind_mph[0] == 10.6


def _all_null(body: dict[str, dict[str, object]]) -> None:
    for variable in ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall"):
        body["hourly"][variable] = [None] * 4


def _variables_absent(body: dict[str, dict[str, object]]) -> None:
    for variable in ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall"):
        del body["hourly"][variable]


def _snow_absent(body: dict[str, dict[str, object]]) -> None:
    del body["hourly"]["snowfall"]


def _only_gusts(body: dict[str, dict[str, object]]) -> None:
    for variable in ("wind_speed_10m", "rain", "showers", "snowfall"):
        body["hourly"][variable] = [None] * 4


@pytest.mark.parametrize(
    "change",
    [_all_null, _variables_absent, _snow_absent, _only_gusts],
    ids=["every-value-null", "variables-absent", "snowfall-absent", "only-gusts"],
)
def test_a_reply_with_no_usable_hour_is_an_unusable_place(
    change: Callable[[dict[str, dict[str, object]]], None],
) -> None:
    provider = ScriptedProvider(json_reply(200, _denver(change)))

    assert _forecast(provider, [DENVER]) == (None,)


def test_an_empty_place_among_good_ones_is_the_only_one_dropped(
    caplog: pytest.LogCaptureFixture,
) -> None:
    body = copy.deepcopy(fixture_json(THREE))
    assert isinstance(body, list)
    _all_null(body[1])

    forecasts = _forecast(ScriptedProvider(json_reply(200, body)), [DALLAS, CHICAGO, DULUTH])

    assert forecasts[1] is None
    assert forecasts[0] is not None
    assert forecasts[2] is not None
    assert "outcome=partial unusable=1 of 3" in caplog.text


def test_a_place_with_some_null_hours_is_a_forecast_with_gaps() -> None:
    def gaps(body: dict[str, dict[str, object]]) -> None:
        body["hourly"]["wind_speed_10m"] = [None, None, None, 4.2]

    forecast = _only(_forecast(ScriptedProvider(json_reply(200, _denver(gaps))), [DENVER]))

    assert forecast.wind_mph == (None, None, None, 4.2)
    assert forecast.has_usable_hour()


def test_other_units_are_converted_to_mph_and_inches() -> None:
    def metric(body: dict[str, dict[str, object]]) -> None:
        body["hourly_units"].update(
            {"wind_speed_10m": "km/h", "rain": "mm", "showers": "mm", "snowfall": "cm"}
        )
        body["hourly"].update(
            {
                "wind_speed_10m": [40.2336, 0, 0, 0],
                "rain": [2.54, 0, 0, 0],
                "snowfall": [2.54, 0, 0, 0],
            }
        )

    forecast = _only(_forecast(ScriptedProvider(json_reply(200, _denver(metric))), [DENVER]))

    assert forecast.wind_mph[0] == 25.0
    assert forecast.rain_in_hr[0] == 0.1
    # Snowfall is depth: 2.54 cm of snow is 1 inch, not a water equivalent.
    assert forecast.snow_in_hr[0] == 1.0


@pytest.mark.parametrize(
    "change",
    [
        lambda b: b["hourly_units"].update({"wind_speed_10m": "furlong/fortnight"}),
        lambda b: b["hourly_units"].update({"snowfall": "mm"}),
        lambda b: b["hourly_units"].update({"time": "iso8601"}),
        lambda b: b["hourly"].update({"time": [FIRST_STAMP + 3600 * (i + 1) for i in range(4)]}),
        lambda b: b["hourly"].update({"time": ["2026-12-12T23:00"] * 4}),
        lambda b: b["hourly"].update(
            {"time": [FIRST_STAMP, FIRST_STAMP + 3600, FIRST_STAMP + 7200]}
        ),
        lambda b: b["hourly"].update({"rain": [0.0, 0.0, 0.0]}),
        lambda b: b["hourly"].update({"rain": "0.0"}),
        lambda b: b.update({"hourly": []}),
        lambda b: b.pop("hourly_units"),
    ],
    ids=[
        "unknown-speed-unit",
        "snow-in-mm",
        "iso-times",
        "times-shifted",
        "string-times",
        "too-few-times",
        "short-series",
        "series-not-a-list",
        "hourly-not-an-object",
        "no-units",
    ],
)
def test_a_place_with_an_unusable_reply_is_none(
    change: Callable[[dict[str, dict[str, object]]], object],
) -> None:
    body = copy.deepcopy(fixture_json(THREE))
    assert isinstance(body, list)
    change(body[1])

    forecasts = _forecast(ScriptedProvider(json_reply(200, body)), [DALLAS, CHICAGO, DULUTH])

    assert forecasts[1] is None
    assert forecasts[0] is not None
    assert forecasts[2] is not None


def test_a_forecast_the_value_type_refuses_is_an_unusable_place(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(**kwargs: object) -> HourlyForecast:
        raise ValueError("every hourly series must have the same length")

    monkeypatch.setattr(open_meteo, "HourlyForecast", refuse)

    assert _forecast(ScriptedProvider(raw_reply(200, fixture_text(ONE))), [DENVER]) == (None,)


# Forecast horizon


def test_horizon_is_today_plus_14_days_at_23_utc() -> None:
    weather = OpenMeteoForecast(transport=ScriptedProvider().transport, clock=lambda: NOW)

    assert weather.last_forecast_hour() == datetime(2026, 12, 26, 23, 0, tzinfo=UTC)


def test_window_past_the_horizon_is_clamped_and_padded_with_none() -> None:
    last = datetime(2026, 12, 26, 23, 0, tzinfo=UTC)
    start = last - timedelta(hours=3)

    def shifted(body: dict[str, dict[str, object]]) -> None:
        first = int(start.timestamp())
        body["hourly"]["time"] = [first + 3600 * i for i in range(4)]

    provider = ScriptedProvider(json_reply(200, _denver(shifted)))

    forecast = _only(_forecast(provider, [DENVER], start=start, hours=10))

    assert provider.last.url.params["end_hour"] == "2026-12-26T23:00"
    assert forecast.hours == 10
    assert forecast.wind_mph == (10.6, 10.1, 1.7, 4.2, None, None, None, None, None, None)
    assert forecast.snow_in_hr[4:] == (None,) * 6


def test_window_wholly_past_the_horizon_asks_nothing_and_has_no_forecast() -> None:
    provider = ScriptedProvider()
    start = datetime(2026, 12, 27, 0, 0, tzinfo=UTC)

    forecasts = _forecast(provider, [DALLAS, DENVER], start=start, hours=3)

    assert provider.requests == []
    assert forecasts == (None, None)


def test_the_400_for_a_window_past_the_horizon_is_a_bad_response() -> None:
    provider = ScriptedProvider(raw_reply(400, fixture_text(HORIZON_400)))

    with pytest.raises(ProviderBadResponseError, match="status 400"):
        _forecast(provider, [DENVER])

    assert len(provider.requests) == 1


# Errors and retry


@pytest.mark.parametrize(
    ("script", "requests"),
    [
        ((json_reply(429, {"error": True, "reason": "limit"}),) * 2, 2),
        ((json_reply(500, {}), json_reply(502, {})), 2),
        ((httpx.ReadTimeout("read timed out"),), 1),
        ((httpx.ConnectError("refused"),) * 2, 2),
    ],
    ids=["quota", "server-error", "read-timeout", "connect-error"],
)
def test_outages_and_quota_are_unavailable(
    script: tuple[httpx.Response | Exception, ...], requests: int
) -> None:
    provider = ScriptedProvider(*script)

    with pytest.raises(ProviderUnavailableError):
        _forecast(provider, [DENVER])

    assert len(provider.requests) == requests


def test_one_retry_recovers_from_a_429() -> None:
    provider = ScriptedProvider(json_reply(429, {}), raw_reply(200, fixture_text(ONE)))

    assert _only(_forecast(provider, [DENVER])).hours == 4
    assert len(provider.requests) == 2


# Input checks


def test_max_places_per_request_is_100() -> None:
    assert OpenMeteoForecast().max_places_per_request == 100


@pytest.mark.parametrize(
    ("places", "start", "hours", "message"),
    [
        ([], START, 4, "places"),
        ([DENVER] * 101, START, 4, "places"),
        ([LatLon(91, 0)], START, 4, "coordinates"),
        ([DENVER], datetime(2026, 12, 12, 23, 0), 4, "UTC"),
        ([DENVER], START.replace(minute=30), 4, "on the hour"),
        ([DENVER], START, 0, "hours"),
        ([DENVER], START, 385, "hours"),
    ],
    ids=[
        "none",
        "too-many",
        "bad-coordinate",
        "naive",
        "off-the-hour",
        "zero-hours",
        "too-many-hours",
    ],
)
def test_invalid_arguments_raise_before_any_request(
    places: list[LatLon], start: datetime, hours: int, message: str
) -> None:
    provider = ScriptedProvider()

    with pytest.raises(ValueError, match=message):
        _forecast(provider, places, start=start, hours=hours)

    assert provider.requests == []


@pytest.mark.parametrize(("extra", "accepted"), [(0, True), (1, False)], ids=["at-cap", "one-over"])
def test_the_reply_cap_is_8_mib(extra: int, accepted: bool) -> None:
    text = fixture_text(ONE).encode()
    body = text + b" " * (8 * 1024 * 1024 - len(text) + extra)
    provider = ScriptedProvider(httpx.Response(200, content=body))

    if accepted:
        assert _only(_forecast(provider, [DENVER])).hours == 4
    else:
        with pytest.raises(ProviderBadResponseError, match="too_large"):
            _forecast(provider, [DENVER])
