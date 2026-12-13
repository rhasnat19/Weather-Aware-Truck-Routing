# Docs, checked 2026-12-13: https://open-meteo.com/en/docs
"""Open-Meteo hourly forecasts in mph and inches; data CC BY 4.0, free tier non-commercial."""

import functools
import logging
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from datetime import time as clock_time

import httpx
from django.utils import timezone

from apps.routing.domain.geometry import LatLon
from apps.routing.domain.plan import Attribution
from apps.routing.exceptions import (
    ProviderBadResponseError,
    ProviderPayloadError,
    ProviderUnavailableError,
)
from apps.routing.providers.base import HourlyForecast
from apps.routing.providers.http import (
    LazyClient,
    QueryParams,
    Reply,
    Sleep,
    default_transport,
    fetch_json,
    is_unavailable_status,
    log_bad_reply,
)
from apps.routing.providers.payload import list_at, number_or_none

logger = logging.getLogger(__name__)

PROVIDER = "open-meteo"
OPERATION = "forecast"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_ATTRIBUTION = Attribution(
    label="Weather data by Open-Meteo.com (CC BY 4.0)", url="https://open-meteo.com/"
)

MAX_PLACES_PER_REQUEST = 100
# Decoded bytes; 100 places over the longest 384-hour window measure about 1.5 MiB.
MAX_REPLY_BYTES = 8 * 1024 * 1024
# The API answers 400 to the whole request if end_hour passes UTC today + 15 days; a day spare.
HORIZON_DAYS = 14
MAX_HOURS = 16 * 24
HOUR = timedelta(hours=1)

WIND = "wind_speed_10m"
GUST = "wind_gusts_10m"
RAIN = "rain"
SHOWERS = "showers"
SNOW = "snowfall"
HOURLY_VARIABLES = (WIND, GUST, RAIN, SHOWERS, SNOW)
# Unit labels the API reports, with factors to mph and inches (snowfall is depth: cm, not mm).
SPEED_UNITS = {"mp/h": 1.0, "km/h": 1 / 1.609344}
RAIN_UNITS = {"inch": 1.0, "mm": 1 / 25.4}
SNOW_UNITS = {"inch": 1.0, "cm": 1 / 2.54}
UNITS_BY_VARIABLE: Mapping[str, Mapping[str, float]] = {
    WIND: SPEED_UNITS,
    GUST: SPEED_UNITS,
    RAIN: RAIN_UNITS,
    SHOWERS: RAIN_UNITS,
    SNOW: SNOW_UNITS,
}
# Beyond these a value is treated as unusable, not as extreme weather.
MAX_WIND_MPH = 300.0
MAX_RATE_IN_HR = 50.0
CEILING_BY_VARIABLE = {
    WIND: MAX_WIND_MPH,
    GUST: MAX_WIND_MPH,
    RAIN: MAX_RATE_IN_HR,
    SHOWERS: MAX_RATE_IN_HR,
    SNOW: MAX_RATE_IN_HR,
}
# Finer than the provider's own precision, so float noise cannot cross a band edge.
DECIMALS = 4

type Series = list[float | None]


class OpenMeteoForecast:
    def __init__(
        self,
        *,
        transport: httpx.BaseTransport | None = None,
        sleep: Sleep = time.sleep,
        clock: Callable[[], datetime] = timezone.now,
    ) -> None:
        self._client = _shared_client() if transport is None else LazyClient(lambda: transport)
        self._sleep = sleep
        self._clock = clock
        self.max_places_per_request = MAX_PLACES_PER_REQUEST

    def last_forecast_hour(self) -> datetime:
        today = self._clock().astimezone(UTC).date()
        return datetime.combine(today + timedelta(days=HORIZON_DAYS), clock_time(23), tzinfo=UTC)

    def hourly(
        self, *, places: Sequence[LatLon], start: datetime, hours: int
    ) -> tuple[HourlyForecast | None, ...]:
        _check_request(places, start, hours, self.max_places_per_request)
        last = min(start + (hours - 1) * HOUR, self.last_forecast_hour())
        if last < start:
            logger.info("provider=%s op=%s outcome=beyond_horizon", PROVIDER, OPERATION)
            return (None,) * len(places)
        asked = (last - start) // HOUR + 1
        reply = fetch_json(
            self._client.get(),
            FORECAST_URL,
            params=forecast_params(places, start, last),
            provider=PROVIDER,
            operation=OPERATION,
            sleep=self._sleep,
            max_bytes=MAX_REPLY_BYTES,
        )
        forecasts = _forecasts_from_reply(reply, len(places), start, asked, hours)
        unusable = sum(forecast is None for forecast in forecasts)
        if unusable:
            logger.warning(
                "provider=%s op=%s outcome=partial unusable=%d of %d",
                PROVIDER,
                OPERATION,
                unusable,
                len(places),
            )
        return forecasts


@functools.cache
def _shared_client() -> LazyClient:
    return LazyClient(default_transport)


def forecast_params(places: Sequence[LatLon], start: datetime, last: datetime) -> QueryParams:
    return {
        "latitude": ",".join(f"{place.lat:.4f}" for place in places),
        "longitude": ",".join(f"{place.lon:.4f}" for place in places),
        "hourly": ",".join(HOURLY_VARIABLES),
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "GMT",
        "timeformat": "unixtime",
        "start_hour": start.strftime("%Y-%m-%dT%H:%M"),
        # Inclusive: 23:00 to 02:00 returns four hours.
        "end_hour": last.strftime("%Y-%m-%dT%H:%M"),
    }


def parse_forecasts(
    body: object, count: int, start: datetime, asked: int, hours: int
) -> tuple[HourlyForecast | None, ...]:
    # One place comes back as an object, several as an array in request order.
    items = [body] if count == 1 and isinstance(body, dict) else list_at(body, "body")
    if len(items) != count:
        raise ProviderPayloadError("body")
    return tuple(_forecast(item, start, asked, hours) for item in items)


def _forecasts_from_reply(
    reply: Reply, count: int, start: datetime, asked: int, hours: int
) -> tuple[HourlyForecast | None, ...]:
    if reply.status == 200:
        try:
            return parse_forecasts(reply.body, count, start, asked, hours)
        except ProviderPayloadError as err:
            log_bad_reply(PROVIDER, OPERATION, err.path)
            raise
    if is_unavailable_status(reply.status):
        raise ProviderUnavailableError(f"open-meteo forecast: status {reply.status}")
    log_bad_reply(PROVIDER, OPERATION, f"status {reply.status}{_horizon_hint(reply.body)}")
    raise ProviderBadResponseError(f"open-meteo forecast: status {reply.status}")


def _horizon_hint(body: object) -> str:
    reason = body.get("reason") if isinstance(body, dict) else None
    return (
        " (out of allowed range)" if isinstance(reason, str) and "allowed range" in reason else ""
    )


def _forecast(item: object, start: datetime, asked: int, hours: int) -> HourlyForecast | None:
    """One place's series, or None when its reply is unusable as a whole."""
    if not isinstance(item, dict):
        return None
    units, hourly = item.get("hourly_units"), item.get("hourly")
    if not isinstance(units, dict) or not isinstance(hourly, dict):
        return None
    if units.get("time") != "unixtime" or not _times_match(hourly.get("time"), start, asked):
        return None
    series: dict[str, Series] = {}
    for variable in HOURLY_VARIABLES:
        values = _series(hourly.get(variable), units.get(variable), variable, asked)
        if values is None:
            return None
        series[variable] = values
    rain = [
        round(a + b, DECIMALS) if a is not None and b is not None else None
        for a, b in zip(series[RAIN], series[SHOWERS], strict=True)
    ]
    padding: Series = [None] * (hours - asked)
    try:
        forecast = HourlyForecast(
            start=start,
            wind_mph=tuple(series[WIND] + padding),
            gust_mph=tuple(series[GUST] + padding),
            rain_in_hr=tuple(rain + padding),
            snow_in_hr=tuple(series[SNOW] + padding),
        )
    except ValueError:
        return None
    # All nulls, or variables absent: nothing usable came back, so it is not a forecast.
    return forecast if forecast.has_usable_hour() else None


def _times_match(value: object, start: datetime, asked: int) -> bool:
    if not isinstance(value, list) or len(value) != asked:
        return False
    first = int(start.timestamp())
    return all(
        isinstance(stamp, int) and not isinstance(stamp, bool) and stamp == first + i * 3600
        for i, stamp in enumerate(value)
    )


def _series(values: object, unit: object, variable: str, asked: int) -> Series | None:
    """Converted values; a missing variable is all None, a malformed one spoils the place."""
    if values is None:
        return [None] * asked
    factor = UNITS_BY_VARIABLE[variable].get(unit) if isinstance(unit, str) else None
    if factor is None or not isinstance(values, list) or len(values) != asked:
        return None
    ceiling = CEILING_BY_VARIABLE[variable]
    return [_value(value, factor, ceiling) for value in values]


def _value(value: object, factor: float, ceiling: float) -> float | None:
    """Missing, non-finite, negative or implausible values become None, never zero."""
    number = number_or_none(value)
    if number is None or number < 0:
        return None
    converted = round(number * factor, DECIMALS)
    return converted if converted <= ceiling else None


def _check_request(places: Sequence[LatLon], start: datetime, hours: int, max_places: int) -> None:
    if not 1 <= len(places) <= max_places:
        raise ValueError("between 1 and max_places_per_request places per call")
    if any(not (-90 <= p.lat <= 90 and -180 <= p.lon <= 180) for p in places):
        raise ValueError("coordinates must be finite and in range")
    if start.utcoffset() != timedelta(0) or start != start.replace(
        minute=0, second=0, microsecond=0
    ):
        raise ValueError("start must be an aware UTC time on the hour")
    if not 1 <= hours <= MAX_HOURS:
        raise ValueError("hours must be between 1 and 384")
