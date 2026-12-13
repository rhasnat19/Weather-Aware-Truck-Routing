import time
from collections.abc import Iterator, Mapping, Sequence
from datetime import UTC, datetime
from itertools import cycle

import pytest
from pytest_django import Settings

from apps.routing.domain.geometry import LatLon, haversine_miles
from apps.routing.domain.risk import WeatherSample
from apps.routing.exceptions import ProviderBadResponseError
from apps.routing.providers.base import HourlyForecast
from apps.routing.services import weather as weather_service
from apps.routing.services.deadline import Deadline
from apps.routing.services.weather import (
    MAX_WINDOW_HOURS,
    MAX_WORKERS,
    ForecastWindow,
    Gap,
    PlanForecasts,
    cache,
    cache_key,
    fetch_forecasts,
    forecast_window,
    snap,
)
from apps.routing.tests.fakes import (
    DEPARTURE,
    ST_LOUIS,
    TEN_DAYS_OUT,
    FakeWeather,
    chicago_fakes,
    plan_with,
)
from apps.routing.tests.plan_invariants import check_plan_invariants

NEAR_ST_LOUIS = -89.8
# Long enough for every batch that is not held to finish on a slow runner.
HELD_BUDGET_S = 1.0


def utc(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=UTC)


def near_st_louis(batch: Sequence[LatLon]) -> bool:
    return any(place.lon < NEAR_ST_LOUIS for place in batch)


def at_the_destination(batch: Sequence[LatLon]) -> bool:
    # Few enough batches that held ones cannot fill the pool and starve the rest.
    return any(haversine_miles(place, ST_LOUIS) < 15 for place in batch)


@pytest.mark.parametrize(
    ("departure", "last_arrival", "horizon", "start", "hours"),
    [
        (utc(14, 12, 20), utc(14, 17), utc(28, 23), utc(14, 0), 72),
        (utc(14, 0, 30), utc(14, 5), utc(28, 23), utc(14, 0), 72),
        (utc(14, 23), utc(15, 4), utc(28, 23), utc(14, 0), 72),
        (utc(14, 23, 30), utc(15, 4), utc(28, 23), utc(15, 0), 72),
        (utc(14, 12, 20), utc(17, 0, 20), utc(28, 23), utc(14, 0), 96),
        (utc(14, 12, 20), utc(14, 17), utc(15, 14), utc(14, 0), 39),
        (utc(14, 12, 20), utc(14, 17), utc(15, 14, 40), utc(14, 0), 39),
        (utc(1, 0, 20), utc(31, 0), utc(31, 23), utc(1, 0), MAX_WINDOW_HOURS),
    ],
    ids=[
        "afternoon",
        "just-after-midnight",
        "exactly-23h",
        "late-evening-starts-next-day",
        "arrival-after-hour-48",
        "clamped-to-horizon",
        "horizon-off-the-hour",
        "capped-at-16-days",
    ],
)
def test_forecast_window_covers_whole_utc_days(
    departure: datetime, last_arrival: datetime, horizon: datetime, start: datetime, hours: int
) -> None:
    assert forecast_window(
        departure=departure, last_arrival=last_arrival, horizon=horizon
    ) == ForecastWindow(start, hours)


def test_forecast_window_is_none_when_the_horizon_is_before_the_first_step() -> None:
    assert (
        forecast_window(departure=utc(14, 12), last_arrival=utc(14, 18), horizon=utc(13, 23))
        is None
    )


@pytest.mark.parametrize(
    ("step", "index"),
    [
        (utc(14, 0), 0),
        (utc(14, 13), 13),
        (utc(16, 23), 71),
        (utc(17, 0), None),
        (utc(13, 23), None),
        (utc(14, 13, 30), None),
    ],
    ids=["first", "afternoon", "last", "past-the-end", "before-the-start", "off-the-hour"],
)
def test_window_index_of_a_step(step: datetime, index: int | None) -> None:
    assert ForecastWindow(utc(14, 0), 72).index(step) == index


@pytest.mark.parametrize(
    ("point", "snapped", "key_part"),
    [
        (LatLon(41.87811, -87.6298), LatLon(41.88, -87.63), "41.88:-87.63"),
        (LatLon(38.625, -90.1949), LatLon(38.62, -90.19), "38.62:-90.19"),
        (LatLon(-0.001, -0.004), LatLon(0.0, 0.0), "0.00:0.00"),
        (LatLon(40.25, -88.75), LatLon(40.25, -88.75), "40.25:-88.75"),
    ],
    ids=["chicago", "half-way-rounds-to-even-binary", "negative-zero", "heat-cell-lattice"],
)
def test_places_snap_to_two_decimals_with_one_key_each(
    point: LatLon, snapped: LatLon, key_part: str
) -> None:
    window = ForecastWindow(utc(14, 0), 72)

    assert snap(point) == snapped
    assert cache_key(snap(point), window) == f"weather:v1:{key_part}:2026121400:72"


def test_a_second_identical_plan_makes_no_weather_call() -> None:
    weather = FakeWeather(last_hour=TEN_DAYS_OUT)
    fakes = chicago_fakes(weather)
    plan_with(fakes)
    calls = len(weather.calls)

    plan = plan_with(fakes)

    assert calls > 0
    assert len(weather.calls) == calls
    assert check_plan_invariants(plan) == []


def test_a_plan_the_same_day_at_another_hour_reuses_the_cache() -> None:
    weather = FakeWeather(last_hour=TEN_DAYS_OUT)
    fakes = chicago_fakes(weather)
    plan_with(fakes, departure=DEPARTURE.replace(hour=8))
    calls = len(weather.calls)

    plan_with(fakes, departure=DEPARTURE.replace(hour=15))

    assert len(weather.calls) == calls


def test_places_from_failed_batches_are_fetched_again_and_nothing_else() -> None:
    failing = FakeWeather(
        last_hour=TEN_DAYS_OUT, max_places_per_request=5, fail_batch=near_st_louis
    )
    plan_with(chicago_fakes(failing))
    healthy = FakeWeather(last_hour=TEN_DAYS_OUT, max_places_per_request=5)

    plan_with(chicago_fakes(healthy))

    failed = {place for call in failing.failed for place in call.places}
    assert failed
    assert set(healthy.places_asked) == failed


def test_places_with_an_unusable_reply_are_not_cached() -> None:
    gappy = FakeWeather(last_hour=TEN_DAYS_OUT, unusable=lambda place: place.lon < NEAR_ST_LOUIS)
    plan_with(chicago_fakes(gappy))
    healthy = FakeWeather(last_hour=TEN_DAYS_OUT)

    plan_with(chicago_fakes(healthy))

    assert healthy.places_asked
    assert all(place.lon < NEAR_ST_LOUIS for place in healthy.places_asked)


def test_a_batch_with_a_bad_reply_is_a_partial_failure() -> None:
    weather = FakeWeather(
        last_hour=TEN_DAYS_OUT,
        max_places_per_request=5,
        fail_batch=near_st_louis,
        failure=lambda: ProviderBadResponseError("garbled"),
    )

    plan = plan_with(chicago_fakes(weather))

    assert check_plan_invariants(plan) == []
    assert any(route.miles_by_level.unknown > 0 for route in plan.routes)


def test_an_unexpected_batch_error_is_not_mistaken_for_a_provider_outage() -> None:
    weather = FakeWeather(
        last_hour=TEN_DAYS_OUT, fail_batch=lambda batch: True, failure=lambda: KeyError("bug")
    )

    with pytest.raises(KeyError, match="bug"):
        plan_with(chicago_fakes(weather))


def test_batches_never_exceed_the_providers_limit() -> None:
    weather = FakeWeather(last_hour=TEN_DAYS_OUT, max_places_per_request=7)

    plan_with(chicago_fakes(weather))

    sizes = [len(call.places) for call in weather.calls]
    assert max(sizes) == 7
    assert len(sizes) == -(-sum(sizes) // 7)


def test_batches_run_in_a_bounded_pool() -> None:
    weather = FakeWeather(last_hour=TEN_DAYS_OUT, max_places_per_request=3, delay_s=0.01)

    plan_with(chicago_fakes(weather))

    assert len(weather.calls) > MAX_WORKERS
    assert 1 < weather.max_in_flight <= MAX_WORKERS


@pytest.fixture
def held() -> Iterator[FakeWeather]:
    weather = FakeWeather(
        last_hour=TEN_DAYS_OUT, max_places_per_request=5, hold_batch=at_the_destination
    )
    yield weather
    weather.release.set()
    weather.wait_idle()


def test_a_batch_past_the_deadline_counts_as_failed_without_holding_the_response(
    held: FakeWeather, settings: Settings
) -> None:
    settings.ROUTE_PLAN_BUDGET_S = HELD_BUDGET_S
    started = time.monotonic()

    plan = plan_with(chicago_fakes(held))

    assert time.monotonic() - started < HELD_BUDGET_S + 1.5
    assert check_plan_invariants(plan) == []
    assert all(route.miles_by_level.unknown > 0 for route in plan.routes)
    assert held.release.is_set() is False


def test_a_batch_that_finishes_after_the_deadline_is_not_cached(
    held: FakeWeather, settings: Settings
) -> None:
    settings.ROUTE_PLAN_BUDGET_S = HELD_BUDGET_S
    plan_with(chicago_fakes(held))
    held.release.set()
    assert held.wait_idle()
    healthy = FakeWeather(last_hour=TEN_DAYS_OUT, max_places_per_request=5)

    plan_with(chicago_fakes(healthy))

    held_places = {p for call in held.calls if at_the_destination(call.places) for p in call.places}
    assert len(held_places) < len(set(held.places_asked))
    assert set(healthy.places_asked) == held_places


class RecordingCache:
    def __init__(self) -> None:
        self.timeouts: list[tuple[int, int]] = []

    def get_many(self, keys: Sequence[str]) -> dict[str, object]:
        return dict(cache.get_many(keys))

    def set_many(self, data: Mapping[str, HourlyForecast], timeout: int) -> list[str]:
        self.timeouts.append((timeout, len(data)))
        return list(cache.set_many(dict(data), timeout))


@pytest.fixture
def recording_cache(monkeypatch: pytest.MonkeyPatch) -> RecordingCache:
    recorder = RecordingCache()
    monkeypatch.setattr(weather_service, "cache", recorder)
    return recorder


def places(count: int) -> list[LatLon]:
    return [snap(LatLon(40.0 + i / 100, -90.0)) for i in range(count)]


def test_cache_entries_are_written_in_batches_grouped_by_jittered_ttl(
    recording_cache: RecordingCache,
) -> None:
    jitters = cycle([-3, 0, 3])

    fetch_forecasts(
        provider=FakeWeather(last_hour=TEN_DAYS_OUT),
        places=places(9),
        window=ForecastWindow(utc(14, 0), 72),
        deadline=Deadline.after(5.0, clock=time.monotonic),
        jitter=lambda low, high: next(jitters),
    )

    assert sorted(recording_cache.timeouts) == [(1620, 3), (1800, 3), (1980, 3)]


def test_default_jitter_keeps_every_ttl_within_three_minutes(
    recording_cache: RecordingCache,
) -> None:
    fetch_forecasts(
        provider=FakeWeather(last_hour=TEN_DAYS_OUT),
        places=places(60),
        window=ForecastWindow(utc(14, 0), 72),
        deadline=Deadline.after(5.0, clock=time.monotonic),
    )

    ttls = {timeout for timeout, _ in recording_cache.timeouts}
    assert ttls <= {1800 + 60 * minutes for minutes in range(-3, 4)}
    assert sum(count for _, count in recording_cache.timeouts) == 60


def test_a_cached_value_of_another_shape_is_fetched_again() -> None:
    window = ForecastWindow(utc(14, 0), 72)
    place = LatLon(40.0, -90.0)
    cache.set(cache_key(place, window), {"stale": True})
    weather = FakeWeather(last_hour=TEN_DAYS_OUT)

    fetched = fetch_forecasts(
        provider=weather,
        places=[place],
        window=window,
        deadline=Deadline.after(5.0, clock=time.monotonic),
    )

    assert (fetched.hits, fetched.misses) == (0, 1)
    assert isinstance(fetched.forecasts.by_place[place], HourlyForecast)


def test_fetch_reports_hits_misses_batches_and_failures() -> None:
    window = ForecastWindow(utc(14, 0), 72)
    weather = FakeWeather(
        last_hour=TEN_DAYS_OUT,
        max_places_per_request=4,
        fail_batch=lambda batch: LatLon(40.05, -90.0) in batch,
    )
    deadline = Deadline.after(5.0, clock=time.monotonic)
    fetch_forecasts(provider=weather, places=places(4), window=window, deadline=deadline)

    fetched = fetch_forecasts(provider=weather, places=places(10), window=window, deadline=deadline)

    assert (fetched.hits, fetched.misses, fetched.batches, fetched.failed_batches) == (4, 6, 2, 1)
    assert fetched.forecasts.by_place[LatLon(40.05, -90.0)] is None


def forecast(hours: int, *, wind: float | None = 10.0) -> HourlyForecast:
    return HourlyForecast(
        start=utc(14, 0),
        wind_mph=(wind,) * hours,
        gust_mph=(None,) * hours,
        rain_in_hr=(0.0,) * hours,
        snow_in_hr=(0.0,) * hours,
    )


PLACE = LatLon(40.0, -90.0)
type GapCase = tuple[ForecastWindow | None, Mapping[LatLon, HourlyForecast | None], datetime]

PLAN_FORECASTS: dict[str, GapCase] = {
    "has-a-value": (ForecastWindow(utc(14, 0), 72), {PLACE: forecast(72)}, utc(14, 5)),
    "beyond-the-window": (ForecastWindow(utc(14, 0), 72), {PLACE: forecast(72)}, utc(17, 0)),
    "no-window": (None, {PLACE: None}, utc(14, 5)),
    "place-without-forecast": (ForecastWindow(utc(14, 0), 72), {PLACE: None}, utc(14, 5)),
    "shorter-series": (ForecastWindow(utc(14, 0), 72), {PLACE: forecast(3)}, utc(14, 5)),
    "null-value": (ForecastWindow(utc(14, 0), 72), {PLACE: forecast(72, wind=None)}, utc(14, 5)),
}
EXPECTED_GAPS: dict[str, Gap | None] = {
    "has-a-value": None,
    "beyond-the-window": Gap.BEYOND_WINDOW,
    "no-window": Gap.BEYOND_WINDOW,
    "place-without-forecast": Gap.NO_FORECAST,
    "shorter-series": Gap.NO_VALUE,
    "null-value": Gap.NO_VALUE,
}


@pytest.mark.parametrize("case", sorted(PLAN_FORECASTS))
def test_a_missing_sample_says_why(case: str) -> None:
    window, by_place, step = PLAN_FORECASTS[case]

    found = PlanForecasts(window, by_place).sample(PLACE, step)

    if EXPECTED_GAPS[case] is None:
        assert found == WeatherSample(wind_mph=10.0, gust_mph=None, rain_in_hr=0.0, snow_in_hr=0.0)
    else:
        assert found is EXPECTED_GAPS[case]
