import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from apps.routing.domain.assessment import NoForecastReason, assess
from apps.routing.domain.geometry import LatLon
from apps.routing.domain.plan import (
    CheckpointInterval,
    DecidedBy,
    RecommendationStatus,
    RouteOption,
    RoutePlan,
)
from apps.routing.domain.risk import WeatherSample, weather_sample
from apps.routing.domain.timeline import slider_steps
from apps.routing.exceptions import (
    NoRouteFoundError,
    ProviderBadResponseError,
    ProviderUnavailableError,
    TripTooLongError,
)
from apps.routing.providers.geonames_towns import GEONAMES_ATTRIBUTION
from apps.routing.providers.open_meteo import OPEN_METEO_ATTRIBUTION
from apps.routing.providers.tomtom import TOMTOM_ATTRIBUTION
from apps.routing.services.planning import MAX_WEATHER_PLACES
from apps.routing.services.routes import TRUCK_TARE_LB
from apps.routing.services.weather import snap
from apps.routing.tests.domain.forecast_sources import Weatherman
from apps.routing.tests.fakes import (
    CHICAGO,
    DEPARTURE,
    ST_LOUIS,
    TEN_DAYS_OUT,
    FakeRouting,
    Fakes,
    FakeWeather,
    Zone,
    alternative_routes,
    alternative_vias,
    chicago_fakes,
    plan_with,
    town,
    zones,
)
from apps.routing.tests.plan_invariants import check_plan_invariants

STORM = WeatherSample(wind_mph=60.0, gust_mph=75.0, rain_in_hr=0.2, snow_in_hr=0.0)
WINDY = WeatherSample(wind_mph=38.0, gust_mph=50.0, rain_in_hr=0.0, snow_in_hr=0.0)
HEAVY_RAIN = WeatherSample(wind_mph=12.0, gust_mph=20.0, rain_in_hr=0.3, snow_in_hr=0.0)
VIA_A, VIA_B, VIA_C = alternative_vias(CHICAGO, ST_LOUIS)
DALLAS = LatLon(32.7767, -96.797)
NEW_YORK = LatLon(40.7128, -74.006)


def planned(
    fakes: Fakes,
    *,
    load_lb: int = 42_000,
    interval: CheckpointInterval = CheckpointInterval.MILES_25,
    departure: datetime = DEPARTURE,
) -> RoutePlan:
    plan = plan_with(fakes, load_lb=load_lb, interval=interval, departure=departure)
    assert check_plan_invariants(plan) == []
    return plan


def weather_by(*areas: Zone, last_hour: datetime = TEN_DAYS_OUT) -> FakeWeather:
    return FakeWeather(zones(*areas), last_hour=last_hour)


def by_id(plan: RoutePlan) -> dict[str, RouteOption]:
    return {route.id: route for route in plan.routes}


def test_routes_are_ranked_as_the_weather_along_them_dictates() -> None:
    fakes = chicago_fakes(
        weather_by(Zone(VIA_A, 20, HEAVY_RAIN), Zone(VIA_B, 20, STORM)),
    )

    plan = planned(fakes)

    routes = by_id(plan)
    assert [route.id for route in plan.routes] == ["A", "B", "C"]
    assert (routes["C"].rank, routes["A"].rank, routes["B"].rank) == (1, 2, 3)
    assert routes["B"].miles_by_level.no_travel > 0
    assert routes["A"].miles_by_level.high > 0
    assert plan.recommendation.route_id == "C"
    assert plan.recommendation.status is RecommendationStatus.RECOMMENDED
    assert plan.recommendation.decided_by is DecidedBy.HIGH_MILES
    assert plan.recommendation.fastest_route_id == "A"
    assert plan.recommendation.extra_travel_time_s > 0


@pytest.mark.parametrize(
    ("load_lb", "winner", "decided_by"),
    [(25_000, "A", DecidedBy.HIGH_MILES), (42_000, "C", DecidedBy.SEVERE_MILES)],
    ids=["25000-lb", "42000-lb"],
)
def test_the_load_changes_which_route_wins(
    load_lb: int, winner: str, decided_by: DecidedBy
) -> None:
    # 38 mph is High on its own and Severe over 40,000 lb; B always crosses a storm.
    fakes = chicago_fakes(
        weather_by(Zone(VIA_A, 15, WINDY), Zone(VIA_B, 20, STORM), Zone(VIA_C, 30, HEAVY_RAIN)),
    )

    plan = planned(fakes, load_lb=load_lb, interval=CheckpointInterval.MILES_10)

    assert plan.recommendation.route_id == winner
    assert plan.recommendation.decided_by is decided_by
    assert by_id(plan)["B"].rank == 3


def test_the_router_gets_the_gross_weight_and_asks_for_two_alternatives() -> None:
    fakes = chicago_fakes()

    planned(fakes, load_lb=25_000)

    first = fakes.routing.calls[0]
    assert (first.gross_weight_lb, first.alternatives, first.via) == (
        TRUCK_TARE_LB + 25_000,
        2,
        None,
    )
    assert (first.origin, first.destination, first.departure) == (CHICAGO, ST_LOUIS, DEPARTURE)
    assert len(fakes.routing.calls) == 1


def test_routes_report_their_own_measured_length_and_time() -> None:
    fakes = chicago_fakes()

    plan = planned(fakes)

    for route in plan.routes:
        assert route.distance_miles == route.checkpoints[-1].mile
        assert route.arrival_time == route.checkpoints[-1].eta


def test_a_partial_weather_failure_gives_unknown_miles_and_a_provisional_verdict() -> None:
    # Small batches, and every batch holding a place near St. Louis fails.
    weather = FakeWeather(
        last_hour=TEN_DAYS_OUT,
        max_places_per_request=5,
        fail_batch=lambda batch: any(place.lon < -89.8 for place in batch),
    )
    fakes = chicago_fakes(weather)

    plan = planned(fakes)

    best = by_id(plan)[plan.recommendation.route_id]
    assert weather.failed
    assert len(weather.failed) < len(weather.calls)
    assert best.miles_by_level.unknown > 0
    assert plan.recommendation.status is RecommendationStatus.PROVISIONAL
    unknown = [cp for cp in best.checkpoints if cp.risk_level is None]
    assert unknown
    assert {cp.reason for cp in unknown} == {NoForecastReason.UNAVAILABLE.value}


def test_a_total_weather_failure_is_provider_unavailable() -> None:
    weather = FakeWeather(last_hour=TEN_DAYS_OUT, fail_batch=lambda batch: True)

    with pytest.raises(ProviderUnavailableError, match="no forecast for any place"):
        plan_with(chicago_fakes(weather))


def test_weather_replies_unusable_for_every_place_are_provider_unavailable() -> None:
    weather = FakeWeather(last_hour=TEN_DAYS_OUT, unusable=lambda place: True)

    with pytest.raises(ProviderUnavailableError, match="no forecast for any place"):
        plan_with(chicago_fakes(weather))


def test_an_eta_past_the_forecast_horizon_has_no_forecast_and_the_verdict_is_provisional() -> None:
    # Departure 12:20; the last forecast is stamped 14:00, so slider hours 0 and 1 have one.
    fakes = chicago_fakes(FakeWeather(last_hour=DEPARTURE.replace(hour=14, minute=0)))

    plan = planned(fakes)

    route = plan.routes[0]
    late = [cp for cp in route.checkpoints if cp.eta > DEPARTURE.replace(hour=14, minute=0)]
    assert late
    assert all(cp.risk_level is None for cp in late)
    assert {cp.reason for cp in late} == {NoForecastReason.BEYOND_HORIZON.value}
    assert route.checkpoints[0].risk_level is not None
    assert [hour.risk_level is not None for hour in route.hourly[:3]] == [True, True, False]
    assert {hour.reason for hour in route.hourly[2:]} == {NoForecastReason.NOT_PUBLISHED.value}
    assert plan.heatmap.available_hours == 2
    assert plan.recommendation.status is RecommendationStatus.PROVISIONAL


def test_a_trip_wholly_past_the_horizon_makes_no_weather_call_and_is_not_an_outage() -> None:
    weather = FakeWeather(last_hour=DEPARTURE - timedelta(days=1))
    fakes = chicago_fakes(weather)

    plan = planned(fakes)

    assert weather.calls == []
    assert plan.heatmap.available_hours == 0
    assert plan.recommendation.status is RecommendationStatus.PROVISIONAL
    assert all(route.average_risk is None for route in plan.routes)


def test_an_oversized_trip_is_refused_before_any_weather_call() -> None:
    routes = alternative_routes(DALLAS, NEW_YORK, spread_miles=80, spacing_miles=0.5)
    weather = FakeWeather(last_hour=TEN_DAYS_OUT)
    fakes = Fakes(routing=FakeRouting(routes), weather=weather)

    with pytest.raises(TripTooLongError, match="weather places"):
        plan_with(fakes, origin=DALLAS, destination=NEW_YORK, interval=CheckpointInterval.MILES_10)

    assert weather.calls == []


def test_the_same_long_trip_fits_at_a_wider_interval() -> None:
    routes = alternative_routes(DALLAS, NEW_YORK, spread_miles=80, spacing_miles=0.5)
    weather = FakeWeather(last_hour=TEN_DAYS_OUT)
    fakes = Fakes(routing=FakeRouting(routes), weather=weather)

    plan = plan_with(
        fakes, origin=DALLAS, destination=NEW_YORK, interval=CheckpointInterval.MILES_25
    )

    assert check_plan_invariants(plan) == []
    assert len(set(weather.places_asked)) <= MAX_WEATHER_PLACES


def test_weather_is_asked_once_per_snapped_place() -> None:
    weather = FakeWeather(last_hour=TEN_DAYS_OUT)

    plan = planned(chicago_fakes(weather))

    asked = weather.places_asked
    expected = {snap(LatLon(cp.lat, cp.lon)) for route in plan.routes for cp in route.checkpoints}
    expected |= {snap(LatLon(cell.lat, cell.lon)) for cell in plan.heatmap.cells}
    assert len(asked) == len(set(asked))
    assert set(asked) == expected
    assert all(place == snap(place) for place in asked)


def test_the_truck_reads_its_nearest_checkpoints_forecast_for_each_hour() -> None:
    forecast = Weatherman(horizon_end=TEN_DAYS_OUT)
    fakes = chicago_fakes(FakeWeather(forecast, last_hour=TEN_DAYS_OUT))

    plan = planned(fakes)

    route = plan.routes[1]
    steps = slider_steps(DEPARTURE)
    for hour in (0, 2, 4, 30, 48):
        entry = route.hourly[hour]
        checkpoint = route.checkpoints[entry.checkpoint_index]
        there = fakes.weather.hourly(
            places=[snap(LatLon(checkpoint.lat, checkpoint.lon))], start=steps[hour], hours=1
        )[0]
        assert there is not None
        sample = weather_sample(
            wind_mph=there.wind_mph[0],
            gust_mph=there.gust_mph[0],
            rain_in_hr=there.rain_in_hr[0],
            snow_in_hr=there.snow_in_hr[0],
        )
        expected = assess(sample, load_lb=42_000, missing_reason=NoForecastReason.UNAVAILABLE)
        assert (entry.weather, entry.risk_level, entry.reason) == (
            expected.weather,
            expected.risk_level,
            expected.reason,
        )
    assert route.hourly[48].arrived
    assert route.hourly[48].checkpoint_index == len(route.checkpoints) - 1


def test_towns_name_the_routes_and_their_checkpoints() -> None:
    towns = [
        town("Midway", "IL", VIA_A.lat, VIA_A.lon, 80_000),
        town("Westfield", "IL", VIA_B.lat, VIA_B.lon, 60_000),
        town("Eastburg", "IL", VIA_C.lat, VIA_C.lon, 40_000),
    ]

    plan = planned(chicago_fakes(towns=towns))

    assert [route.name for route in plan.routes] == [
        "Via Midway",
        "Via Westfield",
        "Via Eastburg",
    ]
    first = plan.routes[0]
    named = [cp.place for cp in first.checkpoints if cp.place is not None]
    assert named
    assert {place.name for place in named} == {"Midway, IL"}
    assert all(place.distance_miles <= 25 for place in named)
    assert all(place.distance_miles == round(place.distance_miles, 1) for place in named)
    assert first.checkpoints[0].place is None
    assert plan.attributions == (TOMTOM_ATTRIBUTION, OPEN_METEO_ATTRIBUTION, GEONAMES_ATTRIBUTION)


def test_with_no_town_nearby_nothing_is_named_and_geonames_is_not_credited() -> None:
    plan = planned(chicago_fakes())

    assert [route.name for route in plan.routes] == [None, None, None]
    assert all(cp.place is None for route in plan.routes for cp in route.checkpoints)
    assert all(hour.place is None for route in plan.routes for hour in route.hourly)
    assert plan.attributions == (TOMTOM_ATTRIBUTION, OPEN_METEO_ATTRIBUTION)


@pytest.mark.parametrize(
    "error",
    [
        NoRouteFoundError("none"),
        ProviderUnavailableError("down"),
        ProviderBadResponseError("garbled"),
    ],
    ids=lambda error: type(error).__name__,
)
def test_a_failed_first_routing_call_fails_the_plan_without_weather(error: Exception) -> None:
    fakes = chicago_fakes()
    fakes.routing = FakeRouting((), error=error)

    with pytest.raises(type(error)):
        plan_with(fakes)

    assert fakes.weather.calls == []


def test_no_route_from_the_router_is_no_route_found() -> None:
    fakes = chicago_fakes()
    fakes.routing = FakeRouting(())

    with pytest.raises(NoRouteFoundError, match="no route"):
        plan_with(fakes)


def test_each_plan_logs_one_line_of_timings_and_counts_without_places(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="apps.routing.services.planning")

    planned(chicago_fakes())

    lines = [r.getMessage() for r in caplog.records if r.name == "apps.routing.services.planning"]
    assert len(lines) == 1
    fields = dict(part.split("=", 1) for part in lines[0].split()[1:])
    assert set(fields) == {
        "routes",
        "routing_calls",
        "checkpoints",
        "cells",
        "places",
        "routing_ms",
        "weather_ms",
        "hits",
        "misses",
        "batches",
        "failed_batches",
        "compute_ms",
        "total_ms",
    }
    assert all(value.isdigit() for value in fields.values())
    assert fields["routes"] == "3"


SWEEP_WEATHER = {
    "full": lambda: FakeWeather(Weatherman(horizon_end=TEN_DAYS_OUT), last_hour=TEN_DAYS_OUT),
    "horizon-after-3h": lambda: FakeWeather(
        Weatherman(horizon_end=TEN_DAYS_OUT), last_hour=DEPARTURE + timedelta(hours=3)
    ),
    "past-horizon": lambda: FakeWeather(last_hour=DEPARTURE - timedelta(days=1)),
    "west-batches-fail": lambda: FakeWeather(
        Weatherman(horizon_end=TEN_DAYS_OUT),
        last_hour=TEN_DAYS_OUT,
        max_places_per_request=9,
        fail_batch=lambda batch: any(place.lon < -89.0 for place in batch),
    ),
}


@pytest.mark.parametrize("interval", list(CheckpointInterval), ids=lambda i: f"{i.value}mi")
@pytest.mark.parametrize("count", [1, 2, 3], ids=lambda n: f"{n}-routes")
@pytest.mark.parametrize("weather", sorted(SWEEP_WEATHER))
@pytest.mark.parametrize("load_lb", [25_000, 42_000])
def test_every_plan_passes_the_contract_invariants(
    interval: CheckpointInterval, count: int, weather: str, load_lb: int
) -> None:
    fakes = chicago_fakes(SWEEP_WEATHER[weather](), count=count, detour=None)

    plan = planned(fakes, load_lb=load_lb, interval=interval)

    assert len(plan.routes) == count
    assert all(len(route.hourly) == 49 for route in plan.routes)
    assert all(len(cell.levels) == 49 for cell in plan.heatmap.cells)


def test_a_departure_in_a_local_zone_is_planned_in_utc() -> None:
    chicago_time = DEPARTURE.astimezone(ZoneInfo("America/Chicago"))

    plan = planned(chicago_fakes(), departure=chicago_time)

    assert plan.departure_time.tzinfo is UTC
    assert plan.departure_time == DEPARTURE
    assert all(route.checkpoints[0].eta.tzinfo is UTC for route in plan.routes)


def test_a_naive_departure_is_refused() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        plan_with(chicago_fakes(), departure=DEPARTURE.replace(tzinfo=None))
