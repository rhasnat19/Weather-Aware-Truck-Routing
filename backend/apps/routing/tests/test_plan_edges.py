"""Truck-hour reasons for missing weather, and the weather-place limit at its boundary."""

from datetime import datetime, timedelta

import pytest

from apps.routing.domain.assessment import NoForecastReason
from apps.routing.domain.geometry import LatLon, haversine_miles
from apps.routing.domain.plan import RecommendationStatus
from apps.routing.domain.risk import WeatherSample
from apps.routing.exceptions import ProviderUnavailableError, TripTooLongError
from apps.routing.services import planning
from apps.routing.services import weather as weather_service
from apps.routing.services.weather import snap
from apps.routing.tests.fakes import (
    CALM,
    CHICAGO,
    DEPARTURE,
    ST_LOUIS,
    TEN_DAYS_OUT,
    FakeWeather,
    alternative_vias,
    chicago_fakes,
    plan_with,
)


def test_a_truck_hour_whose_place_failed_to_fetch_reads_forecast_unavailable() -> None:
    origin = snap(CHICAGO)
    weather = FakeWeather(
        last_hour=TEN_DAYS_OUT,
        max_places_per_request=1,
        fail_batch=lambda batch: origin in batch,
    )

    plan = plan_with(chicago_fakes(weather))

    first_hour = plan.routes[0].hourly[0]
    assert weather.failed, "the batch holding the origin must have failed"
    assert first_hour.checkpoint_index == 0
    assert first_hour.weather is None
    assert first_hour.risk_level is None
    assert first_hour.reason == NoForecastReason.UNAVAILABLE.value


def test_a_truck_hour_the_forecast_has_no_value_for_reads_not_published() -> None:
    cut = DEPARTURE + timedelta(hours=3)

    def first_three_hours(place: LatLon, step: datetime) -> WeatherSample | None:
        return CALM if step < cut else None

    plan = plan_with(chicago_fakes(FakeWeather(first_three_hours, last_hour=TEN_DAYS_OUT)))

    hourly = plan.routes[0].hourly
    assert hourly[1].weather is not None
    assert hourly[3].arrived is False
    assert hourly[3].weather is None
    assert hourly[3].reason == NoForecastReason.NOT_PUBLISHED.value


def _places_in_the_chicago_plan() -> int:
    weather = FakeWeather(last_hour=TEN_DAYS_OUT)
    plan_with(chicago_fakes(weather))
    return len(set(weather.places_asked))


def test_a_plan_needing_exactly_the_place_limit_is_planned(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    places = _places_in_the_chicago_plan()
    monkeypatch.setattr(planning, "MAX_WEATHER_PLACES", places)
    weather = FakeWeather(last_hour=TEN_DAYS_OUT)

    plan = plan_with(chicago_fakes(weather))

    assert len(plan.routes) == 3


def test_a_plan_needing_one_place_over_the_limit_is_refused_before_any_weather_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    places = _places_in_the_chicago_plan()
    monkeypatch.setattr(planning, "MAX_WEATHER_PLACES", places - 1)
    weather = FakeWeather(last_hour=TEN_DAYS_OUT)

    with pytest.raises(TripTooLongError, match=f"{places} weather places"):
        plan_with(chicago_fakes(weather))

    assert weather.calls == []


class ClockJumpWeather(FakeWeather):
    """Moves the plan's clock to `at` seconds once routing is done, when the horizon is asked."""

    def __init__(self, now: list[float], at: float) -> None:
        super().__init__(last_hour=TEN_DAYS_OUT, delay_s=0.05)
        self._now = now
        self._at = at

    def last_forecast_hour(self) -> datetime:
        self._now[0] = self._at
        return super().last_forecast_hour()


def test_weather_still_runs_half_a_second_before_the_20_s_plan_budget_ends() -> None:
    now = [0.0]

    plan = plan_with(chicago_fakes(ClockJumpWeather(now, at=19.5)), clock=lambda: now[0])

    assert plan.routes[0].checkpoints[0].weather is not None


def test_no_weather_is_waited_for_once_the_20_s_plan_budget_is_spent() -> None:
    now = [0.0]

    with pytest.raises(ProviderUnavailableError, match="no forecast for any place"):
        plan_with(chicago_fakes(ClockJumpWeather(now, at=20.0)), clock=lambda: now[0])


def test_no_heatmap_hour_is_available_when_only_the_cell_fetches_failed() -> None:
    calm = plan_with(chicago_fakes(FakeWeather(last_hour=TEN_DAYS_OUT)))
    cells = {snap(LatLon(cell.lat, cell.lon)) for cell in calm.heatmap.cells}
    sites = {snap(LatLon(cp.lat, cp.lon)) for route in calm.routes for cp in route.checkpoints}
    assert cells
    assert not cells & sites
    weather_service.cache.clear()
    weather = FakeWeather(
        last_hour=TEN_DAYS_OUT, max_places_per_request=1, fail_batch=lambda batch: batch[0] in cells
    )

    plan = plan_with(chicago_fakes(weather))

    assert weather.failed
    assert plan.heatmap.available_hours == 0
    assert all(level is None for cell in plan.heatmap.cells for level in cell.levels)
    assert all(cp.risk_level is not None for route in plan.routes for cp in route.checkpoints)


def test_a_failed_fetch_on_a_losing_route_leaves_the_verdict_recommended() -> None:
    calm = plan_with(chicago_fakes(FakeWeather(last_hour=TEN_DAYS_OUT)))
    loser = next(i for i, route in enumerate(calm.routes) if route.rank == len(calm.routes))
    via = alternative_vias(CHICAGO, ST_LOUIS)[loser]
    weather_service.cache.clear()
    weather = FakeWeather(
        last_hour=TEN_DAYS_OUT,
        max_places_per_request=1,
        fail_batch=lambda batch: haversine_miles(batch[0], via) <= 15,
    )

    plan = plan_with(chicago_fakes(weather))

    winner = next(route for route in plan.routes if route.rank == 1)
    assert weather.failed
    assert plan.routes[loser].miles_by_level.unknown > 0
    assert plan.routes[loser].rank != 1
    assert winner.miles_by_level.unknown == 0
    assert plan.recommendation.status is RecommendationStatus.RECOMMENDED
