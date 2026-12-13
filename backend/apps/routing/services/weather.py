"""A plan's forecasts: places snapped to about 1 km, cached per place, fetched in batches."""

import logging
import random
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from datetime import time as clock_time
from enum import Enum
from typing import TypeGuard, cast

from django.conf import settings
from django.core.cache import caches
from django.core.cache.backends.base import BaseCache
from django.utils.connection import ConnectionProxy

from apps.routing.domain.checkpoints import forecast_step
from apps.routing.domain.geometry import LatLon
from apps.routing.domain.plan import SLIDER_HOURS
from apps.routing.domain.risk import WeatherSample, weather_sample
from apps.routing.exceptions import ProviderBadResponseError, ProviderUnavailableError
from apps.routing.providers.base import HourlyForecast, WeatherProvider
from apps.routing.services.deadline import Deadline

logger = logging.getLogger(__name__)

SNAP_DECIMALS = 2
CACHE_PREFIX = "weather:v1"
MAX_WORKERS = 6
TTL_JITTER_MINUTES = 3
HOUR = timedelta(hours=1)
# The forecast adapter takes at most 16 days per request.
MAX_WINDOW_HOURS = 16 * 24

# Its own cache, so a busy day of planning cannot evict throttle counters.
cache = cast(BaseCache, ConnectionProxy(caches, "forecasts"))

type Forecasts = Mapping[LatLon, HourlyForecast | None]
type Jitter = Callable[[int, int], int]


def snap(point: LatLon) -> LatLon:
    # Adding 0.0 turns -0.0 into 0.0, so a place has one cache key.
    return LatLon(round(point.lat, SNAP_DECIMALS) + 0.0, round(point.lon, SNAP_DECIMALS) + 0.0)


@dataclass(frozen=True, slots=True)
class ForecastWindow:
    """Hourly steps from start, the same for every place in a plan."""

    start: datetime
    hours: int

    def index(self, step: datetime) -> int | None:
        offset = step - self.start
        if offset % HOUR:
            return None
        index = offset // HOUR
        return index if 0 <= index < self.hours else None


def forecast_window(
    *, departure: datetime, last_arrival: datetime, horizon: datetime
) -> ForecastWindow | None:
    """Whole UTC days from the first step to the later of hour 48 and the last arrival, clamped."""
    first = forecast_step(departure)
    last = forecast_step(max(departure + (SLIDER_HOURS - 1) * HOUR, last_arrival))
    start = datetime.combine(first.date(), clock_time(0), tzinfo=UTC)
    end = datetime.combine(last.date(), clock_time(23), tzinfo=UTC)
    end = min(end, horizon.astimezone(UTC).replace(minute=0, second=0, microsecond=0))
    if end < start:
        return None
    return ForecastWindow(start=start, hours=min((end - start) // HOUR + 1, MAX_WINDOW_HOURS))


def cache_key(place: LatLon, window: ForecastWindow) -> str:
    return f"{CACHE_PREFIX}:{place.lat:.2f}:{place.lon:.2f}:{window.start:%Y%m%d%H}:{window.hours}"


class Gap(Enum):
    """Why a place has no sample at a step."""

    BEYOND_WINDOW = "beyond_window"
    NO_FORECAST = "no_forecast"
    NO_VALUE = "no_value"


@dataclass(frozen=True, slots=True)
class PlanForecasts:
    window: ForecastWindow | None
    by_place: Forecasts

    def sample(self, place: LatLon, step: datetime) -> WeatherSample | Gap:
        index = None if self.window is None else self.window.index(step)
        if index is None:
            return Gap.BEYOND_WINDOW
        forecast = self.by_place.get(place)
        if forecast is None:
            return Gap.NO_FORECAST
        if index >= forecast.hours:
            return Gap.NO_VALUE
        sample = weather_sample(
            wind_mph=forecast.wind_mph[index],
            gust_mph=forecast.gust_mph[index],
            rain_in_hr=forecast.rain_in_hr[index],
            snow_in_hr=forecast.snow_in_hr[index],
        )
        return Gap.NO_VALUE if sample is None else sample


@dataclass(frozen=True, slots=True)
class WeatherFetch:
    forecasts: PlanForecasts
    hits: int
    misses: int
    batches: int
    failed_batches: int


def fetch_forecasts(
    *,
    provider: WeatherProvider,
    places: Sequence[LatLon],
    window: ForecastWindow | None,
    deadline: Deadline,
    jitter: Jitter = random.randint,
) -> WeatherFetch:
    """Cached forecasts first, then the misses in parallel batches until the deadline."""
    if window is None:
        return WeatherFetch(PlanForecasts(None, dict.fromkeys(places)), 0, 0, 0, 0)
    keys = {place: cache_key(place, window) for place in places}
    cached = cache.get_many(list(keys.values()))
    forecasts: dict[LatLon, HourlyForecast | None] = {}
    misses: list[LatLon] = []
    for place, key in keys.items():
        hit = cached.get(key)
        if _usable(hit) and (hit.start, hit.hours) == (window.start, window.hours):
            forecasts[place] = hit
        else:
            misses.append(place)
    if not misses:
        return WeatherFetch(PlanForecasts(window, forecasts), len(forecasts), 0, 0, 0)

    size = provider.max_places_per_request
    batches = [tuple(misses[i : i + size]) for i in range(0, len(misses), size)]
    fetched, failed = _fetch_batches(provider, batches, window, deadline)
    usable = {place: f for place, f in fetched.items() if _usable(f)}
    _store({keys[place]: f for place, f in usable.items()}, jitter=jitter)
    for place in misses:
        forecasts[place] = usable.get(place)
    if all(forecast is None for forecast in forecasts.values()):
        logger.warning(
            "weather unavailable: places=%d batches=%d failed_batches=%d",
            len(places),
            len(batches),
            failed,
        )
        raise ProviderUnavailableError("weather: no forecast for any place")
    return WeatherFetch(
        PlanForecasts(window, forecasts),
        hits=len(places) - len(misses),
        misses=len(misses),
        batches=len(batches),
        failed_batches=failed,
    )


def _usable(forecast: object) -> TypeGuard[HourlyForecast]:
    """A forecast with at least one usable hour; one without is a place with no forecast."""
    return isinstance(forecast, HourlyForecast) and forecast.has_usable_hour()


def _fetch_batches(
    provider: WeatherProvider,
    batches: Sequence[tuple[LatLon, ...]],
    window: ForecastWindow,
    deadline: Deadline,
) -> tuple[dict[LatLon, HourlyForecast | None], int]:
    # Not a with-block: its exit would wait for a batch still running past the deadline.
    pool = ThreadPoolExecutor(
        max_workers=min(len(batches), MAX_WORKERS), thread_name_prefix="weather"
    )
    try:
        futures = [
            pool.submit(provider.hourly, places=batch, start=window.start, hours=window.hours)
            for batch in batches
        ]
        done, _ = wait(futures, timeout=deadline.remaining())
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    fetched: dict[LatLon, HourlyForecast | None] = {}
    failed = 0
    for batch, future in zip(batches, futures, strict=True):
        result = _batch_result(future, finished=future in done, size=len(batch))
        if result is None:
            failed += 1
        else:
            fetched.update(zip(batch, result, strict=True))
    return fetched, failed


def _batch_result(
    future: "Future[tuple[HourlyForecast | None, ...]]", *, finished: bool, size: int
) -> tuple[HourlyForecast | None, ...] | None:
    """The batch's forecasts, or None when it failed or missed the deadline."""
    if not finished:
        logger.warning("weather batch missed the deadline: places=%d", size)
        return None
    error = future.exception()
    if isinstance(error, ProviderUnavailableError | ProviderBadResponseError):
        logger.warning("weather batch failed: code=%s places=%d", error.code, size)
        return None
    if error is not None:
        raise error
    return future.result()


def _store(fresh: Mapping[str, HourlyForecast], *, jitter: Jitter) -> None:
    """set_many takes one timeout, so keys are grouped by their jittered TTL."""
    base = settings.WEATHER_CACHE_TTL_S
    by_ttl: dict[int, dict[str, HourlyForecast]] = {}
    for key, forecast in fresh.items():
        ttl = base + 60 * jitter(-TTL_JITTER_MINUTES, TTL_JITTER_MINUTES)
        by_ttl.setdefault(ttl, {})[key] = forecast
    for ttl, entries in by_ttl.items():
        cache.set_many(entries, timeout=ttl)
