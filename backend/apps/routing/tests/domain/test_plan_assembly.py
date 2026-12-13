"""Plans from plan_routes over the fake providers, for route shapes and edge cases."""

from datetime import UTC, datetime, timedelta

import pytest

from apps.routing.domain.assessment import NoForecastReason, assess
from apps.routing.domain.checkpoints import END_TOLERANCE_MILES
from apps.routing.domain.geometry import LatLon
from apps.routing.domain.plan import (
    CheckpointInterval,
    DecidedBy,
    MilesByLevel,
    RecommendationStatus,
    RoutePlan,
    TruckHour,
)
from apps.routing.domain.risk import RiskLevel, WeatherSample, weather_sample
from apps.routing.domain.timeline import slider_steps
from apps.routing.providers.base import ProviderRoute
from apps.routing.services.weather import snap
from apps.routing.tests.domain.forecast_sources import Steady, Weatherman
from apps.routing.tests.domain.synthetic import (
    SyntheticRoute,
    ends_just_past_a_mark,
    road_like_route,
    straight_points,
)
from apps.routing.tests.fakes import FakeWeather, plan_over, provider_route, steady_route
from apps.routing.tests.plan_invariants import check_plan_invariants

DEPARTURE = datetime(2026, 12, 14, 12, 20, tzinfo=UTC)
ALL_DAY = Weatherman(horizon_end=DEPARTURE + timedelta(days=3))
START = LatLon(36.15, -95.99)
CALM = WeatherSample(wind_mph=5.0, gust_mph=None, rain_in_hr=0.0, snow_in_hr=0.0)
GALE = WeatherSample(wind_mph=60.0, gust_mph=None, rain_in_hr=0.0, snow_in_hr=0.0)
INTERVALS = [CheckpointInterval.MILES_10, CheckpointInterval.MILES_25]


def road(miles: float, seed: int) -> ProviderRoute:
    route = road_like_route(
        start=START, bearing_deg=40.0, length_miles=miles, count=int(miles * 15), seed=seed
    )
    return provider_route(route)


def straight(miles: float, count: int = 11) -> ProviderRoute:
    return steady_route(straight_points(start=START, bearing_deg=60.0, miles=miles, count=count))


SHAPES = {
    "exact-multiple": lambda: straight(100.0),
    "multiple-plus-0.001": lambda: straight(100.001),
    "just-past-the-end-tolerance": lambda: straight(100.0 + 2 * END_TOLERANCE_MILES),
    "shorter-than-interval": lambda: straight(7.0, count=5),
    "two-point": lambda: straight(37.0, count=2),
    "road-like": lambda: road(150.0, seed=21),
}


@pytest.mark.parametrize("interval", list(CheckpointInterval), ids=lambda i: f"{i.value}mi")
@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_a_single_route_plan_passes_every_contract_invariant(
    shape: str, interval: CheckpointInterval
) -> None:
    weather = FakeWeather(ALL_DAY, last_hour=ALL_DAY.horizon_end)

    plan = plan_over([SHAPES[shape]()], weather, departure=DEPARTURE, interval=interval)

    assert check_plan_invariants(plan) == []


def test_a_heat_cell_shows_what_a_checkpoint_there_would_show_that_hour() -> None:
    weather = FakeWeather(ALL_DAY, last_hour=ALL_DAY.horizon_end)
    plan = plan_over(
        [road(200.0, seed=6)], weather, departure=DEPARTURE, interval=CheckpointInterval.MILES_10
    )
    steps = slider_steps(DEPARTURE)

    assert plan.heatmap.available_hours == 49
    for cell in plan.heatmap.cells[::7]:
        for hour in (0, 7, 30, 48):
            reply = weather.hourly(places=[LatLon(cell.lat, cell.lon)], start=steps[hour], hours=1)
            there = reply[0]
            assert there is not None
            sample = weather_sample(
                wind_mph=there.wind_mph[0],
                gust_mph=there.gust_mph[0],
                rain_in_hr=there.rain_in_hr[0],
                snow_in_hr=there.snow_in_hr[0],
            )
            unavailable = NoForecastReason.UNAVAILABLE
            checkpoint = assess(sample, load_lb=42_000, missing_reason=unavailable)
            assert cell.levels[hour] == checkpoint.risk_level


def clean_and_slower() -> ProviderRoute:
    points = straight_points(start=START, bearing_deg=90.0, miles=101.0, count=40)
    return steady_route(points, mph=50.0)


def plan_with_destination(
    routes: list[ProviderRoute],
    interval: CheckpointInterval,
    *,
    sample: WeatherSample | None = GALE,
) -> RoutePlan:
    destination = snap(ends_just_past_a_mark()[-1])
    forecast = Steady(horizon_end=ALL_DAY.horizon_end, sample=CALM, at=((destination, sample),))
    weather = FakeWeather(forecast, last_hour=ALL_DAY.horizon_end)
    return plan_over(routes, weather, departure=DEPARTURE, load_lb=25_000, interval=interval)


@pytest.mark.parametrize("interval", INTERVALS, ids=lambda i: f"{i.value}mi")
def test_a_no_travel_destination_a_few_metres_past_a_mark_means_no_clear_route(
    interval: CheckpointInterval,
) -> None:
    plan = plan_with_destination([steady_route(ends_just_past_a_mark())], interval)

    (route,) = plan.routes
    mark, destination = route.checkpoints[-2:]
    assert (mark.risk_level, destination.risk_level) == (RiskLevel.LOW, RiskLevel.NO_TRAVEL)
    assert destination.span_end_mile - destination.span_start_mile < 0.05
    assert route.miles_by_level.no_travel == 0.1
    assert plan.recommendation.status is RecommendationStatus.NO_CLEAR_ROUTE
    assert check_plan_invariants(plan) == []


@pytest.mark.parametrize("interval", INTERVALS, ids=lambda i: f"{i.value}mi")
def test_a_no_travel_destination_a_few_metres_past_a_mark_ranks_below_a_clean_route(
    interval: CheckpointInterval,
) -> None:
    routes = [steady_route(ends_just_past_a_mark()), clean_and_slower()]

    plan = plan_with_destination(routes, interval)

    recommendation = plan.recommendation
    assert plan.routes[0].checkpoints[-1].risk_level is RiskLevel.NO_TRAVEL
    assert [route.rank for route in plan.routes] == [2, 1]
    assert recommendation.decided_by is DecidedBy.NO_TRAVEL_MILES
    assert (recommendation.winner_value, recommendation.runner_up_value) == (0.0, 0.1)
    assert recommendation.status is RecommendationStatus.RECOMMENDED
    assert check_plan_invariants(plan) == []


@pytest.mark.parametrize("interval", INTERVALS, ids=lambda i: f"{i.value}mi")
def test_no_forecast_at_a_destination_a_few_metres_past_a_mark_is_provisional(
    interval: CheckpointInterval,
) -> None:
    plan = plan_with_destination([steady_route(ends_just_past_a_mark())], interval, sample=None)

    (route,) = plan.routes
    assert route.checkpoints[-2].risk_level is RiskLevel.LOW
    assert route.checkpoints[-1].risk_level is None
    assert route.miles_by_level == MilesByLevel(
        low=route.miles_by_level.low, moderate=0.0, high=0.0, severe=0.0, no_travel=0.0, unknown=0.1
    )
    assert plan.recommendation.status is RecommendationStatus.PROVISIONAL
    assert check_plan_invariants(plan) == []


def test_a_checkpoint_reads_the_forecast_hour_of_its_reported_eta() -> None:
    on_the_hour = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    # Mile 10 is reached 3,600.4 s out: reported as 13:00:00, read from the 13:00 step.
    points = straight_points(start=START, miles=20.0, count=3)
    route = provider_route(SyntheticRoute(tuple(points), (0.0, 3_600.4, 7_200.0)))
    cut = on_the_hour + timedelta(hours=1)
    weather = FakeWeather(
        lambda place, step: CALM if step <= cut else GALE, last_hour=ALL_DAY.horizon_end
    )

    plan = plan_over([route], weather, departure=on_the_hour, interval=CheckpointInterval.MILES_10)

    checkpoint = plan.routes[0].checkpoints[1]
    assert (checkpoint.mile, checkpoint.eta) == (10.0, cut)
    assert checkpoint.risk_level is RiskLevel.LOW


MIDNIGHT = datetime(2026, 12, 14, 0, 0, tzinfo=UTC)
# One rung an hour, so the step a reading came from shows in its wind and its level.
LADDER = (
    (5.0, RiskLevel.LOW),
    (30.0, RiskLevel.MODERATE),
    (40.0, RiskLevel.HIGH),
    (50.0, RiskLevel.SEVERE),
    (60.0, RiskLevel.NO_TRAVEL),
)


def at(hour: int, minute: int = 0) -> datetime:
    return MIDNIGHT + timedelta(hours=hour, minutes=minute)


def rung(step: datetime) -> tuple[float, RiskLevel]:
    return LADDER[(step - MIDNIGHT) // timedelta(hours=1) % len(LADDER)]


def ladder(place: LatLon, step: datetime) -> WeatherSample:
    return WeatherSample(wind_mph=rung(step)[0], gust_mph=None, rain_in_hr=0.0, snow_in_hr=0.0)


def reading(hour: TruckHour) -> tuple[float | None, RiskLevel | None]:
    return (None if hour.weather is None else hour.weather.wind_mph, hour.risk_level)


def ladder_plan(departure: datetime) -> RoutePlan:
    # 60 mi at 60 mph; checkpoints at 0, 50 and 60 mi are reached 0, 50 and 60 minutes out.
    route = steady_route(straight_points(start=START, miles=60.0, count=7))
    weather = FakeWeather(ladder, last_hour=ALL_DAY.horizon_end)
    return plan_over(
        [route],
        weather,
        departure=departure,
        load_lb=25_000,
        interval=CheckpointInterval.MILES_50,
    )


@pytest.mark.parametrize(
    ("departure", "index", "eta", "step"),
    [
        (at(12), 0, at(12), at(12)),
        (at(12), 1, at(12, 50), at(13)),
        (at(12), 2, at(13), at(13)),
        (at(12, 20), 0, at(12, 20), at(13)),
        (at(12, 20), 1, at(13, 10), at(14)),
        (at(12, 20), 2, at(13, 20), at(14)),
    ],
    ids=lambda v: v.strftime("%H:%M") if isinstance(v, datetime) else f"checkpoint-{v}",
)
def test_a_checkpoint_reads_the_step_at_the_end_of_the_hour_it_is_reached_in(
    departure: datetime, index: int, eta: datetime, step: datetime
) -> None:
    plan = ladder_plan(departure)

    checkpoint = plan.routes[0].checkpoints[index]
    assert checkpoint.weather is not None
    assert checkpoint.eta == eta
    assert (checkpoint.weather.wind_mph, checkpoint.risk_level) == rung(step)


DEPARTURES = [(at(12, 20), at(13)), (at(12), at(12))]


@pytest.mark.parametrize(
    ("departure", "first_step"), DEPARTURES, ids=["leaves-12:20", "leaves-12:00"]
)
def test_a_truck_hour_reads_the_step_at_the_end_of_its_hour(
    departure: datetime, first_step: datetime
) -> None:
    plan = ladder_plan(departure)

    read = [reading(hour) for hour in plan.routes[0].hourly[:4]]
    assert read == [rung(first_step + timedelta(hours=h)) for h in range(4)]


@pytest.mark.parametrize(
    ("departure", "first_step"), DEPARTURES, ids=["leaves-12:20", "leaves-12:00"]
)
def test_a_heat_cell_reads_the_step_at_the_end_of_its_hour(
    departure: datetime, first_step: datetime
) -> None:
    plan = ladder_plan(departure)

    expected = tuple(rung(first_step + timedelta(hours=h))[1] for h in range(4))
    assert plan.heatmap.cells
    assert {cell.levels[:4] for cell in plan.heatmap.cells} == {expected}
