"""The plan checker itself: plans from plan_routes over fakes pass, and each break is reported."""

import functools
import itertools
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta, timezone

import pytest

from apps.routing.domain.geometry import LatLon, haversine_miles
from apps.routing.domain.plan import (
    SLIDER_HOURS,
    Checkpoint,
    CheckpointInterval,
    DecidedBy,
    MilesByLevel,
    RecommendationStatus,
    RouteOption,
    RoutePlan,
    TruckHour,
    Weather,
)
from apps.routing.domain.risk import RiskLevel, WeatherSample
from apps.routing.services.weather import snap
from apps.routing.tests.domain.forecast_sources import Steady, Weatherman
from apps.routing.tests.domain.synthetic import (
    SyntheticRoute,
    ends_just_past_a_mark,
    straight_points,
)
from apps.routing.tests.fakes import (
    CHICAGO,
    DEPARTURE,
    ST_LOUIS,
    TEN_DAYS_OUT,
    FakeWeather,
    Zone,
    alternative_vias,
    chicago_fakes,
    plan_over,
    plan_with,
    provider_route,
    steady_route,
    zones,
)
from apps.routing.tests.plan_invariants import check_plan_invariants

START = LatLon(36.15, -95.99)
# A forecast that ends 30 hours out, so available_hours is below the slider's 49.
FORECAST = Weatherman(horizon_end=DEPARTURE + timedelta(hours=30))
CALM = WeatherSample(wind_mph=5.0, gust_mph=None, rain_in_hr=0.0, snow_in_hr=0.0)
GALE = WeatherSample(wind_mph=60.0, gust_mph=None, rain_in_hr=0.0, snow_in_hr=0.0)
# 38 mph is High, and Severe with a load over 40,000 lb.
WINDY = WeatherSample(wind_mph=38.0, gust_mph=50.0, rain_in_hr=0.0, snow_in_hr=0.0)
HEAVY_RAIN = WeatherSample(wind_mph=12.0, gust_mph=20.0, rain_in_hr=0.3, snow_in_hr=0.0)
CENTRAL = timezone(timedelta(hours=-6))
MILES_FIELDS = ("low", "moderate", "high", "severe", "no_travel")


def steady_weather(sample: WeatherSample = CALM) -> FakeWeather:
    return FakeWeather(Steady(horizon_end=TEN_DAYS_OUT, sample=sample), last_hour=TEN_DAYS_OUT)


@functools.cache
def three_routes() -> RoutePlan:
    return plan_with(chicago_fakes(FakeWeather(FORECAST, last_hour=FORECAST.horizon_end)))


@functools.cache
def tiny_no_travel_stretch() -> RoutePlan:
    """One 100.08-mile route with No Travel wind only at its destination, 0.04 mi of stretch."""
    points = ends_just_past_a_mark()
    forecast = Steady(horizon_end=TEN_DAYS_OUT, sample=CALM, at=((snap(points[-1]), GALE),))
    weather = FakeWeather(forecast, last_hour=TEN_DAYS_OUT)
    return plan_over([steady_route(points)], weather, load_lb=25_000)


@functools.cache
def no_forecast_beside_a_calm_route() -> RoutePlan:
    """A: shorter, first and wholly without forecast; B: calm all the way."""
    west = LatLon(START.lat, START.lon - 0.2)
    silent = straight_points(start=west, bearing_deg=270.0, miles=50.0, count=6)
    calm = straight_points(start=START, bearing_deg=90.0, miles=60.0, count=7)
    forecast = Steady(horizon_end=TEN_DAYS_OUT, sample=CALM, silent_west_of=START.lon - 0.1)
    weather = FakeWeather(forecast, last_hour=TEN_DAYS_OUT)
    return plan_over([steady_route(silent), steady_route(calm)], weather, load_lb=25_000)


@functools.cache
def severe_against_high() -> RoutePlan:
    """A has a Severe stretch and no High; B has High miles and no Severe; C is calm."""
    via_a, via_b, _ = alternative_vias(CHICAGO, ST_LOUIS)
    weather = zones(Zone(via_a, 20, WINDY), Zone(via_b, 25, HEAVY_RAIN))
    return plan_with(chicago_fakes(FakeWeather(weather, last_hour=TEN_DAYS_OUT)))


def truck_on_a_stretch_boundary() -> RoutePlan:
    """On the equator the two legs measure exactly alike, so the truck is on mile L/2 at 1 h."""
    points = (LatLon(0.0, -0.3), LatLon(0.0, 0.0), LatLon(0.0, 0.3))
    route = provider_route(SyntheticRoute(points, (0.0, 3_600.0, 7_200.0)))
    return plan_over(
        [route], steady_weather(), load_lb=25_000, interval=CheckpointInterval.MILES_50
    )


def short_route_in(sample: WeatherSample, *, load_lb: int) -> RoutePlan:
    route = steady_route(straight_points(start=START, miles=30.0, count=4))
    return plan_over(
        [route], steady_weather(sample), load_lb=load_lb, interval=CheckpointInterval.MILES_10
    )


# Tampering


def _with_route(plan: RoutePlan, index: int, route: RouteOption) -> RoutePlan:
    routes = list(plan.routes)
    routes[index] = route
    return replace(plan, routes=tuple(routes))


def _with_checkpoint(
    plan: RoutePlan, at: tuple[int, int], change: Callable[[Checkpoint], Checkpoint]
) -> RoutePlan:
    route_index, cp_index = at
    route = plan.routes[route_index]
    cps = list(route.checkpoints)
    cps[cp_index] = change(cps[cp_index])
    return _with_route(plan, route_index, replace(route, checkpoints=tuple(cps)))


def _with_hour(
    plan: RoutePlan, route_index: int, hour: int, change: Callable[[TruckHour], TruckHour]
) -> RoutePlan:
    route = plan.routes[route_index]
    hourly = list(route.hourly)
    hourly[hour] = change(hourly[hour])
    return _with_route(plan, route_index, replace(route, hourly=tuple(hourly)))


def _find(plan: RoutePlan, wanted: Callable[[Checkpoint], bool]) -> tuple[int, int]:
    return next(
        (r, c)
        for r, route in enumerate(plan.routes)
        for c, cp in enumerate(route.checkpoints)
        if wanted(cp)
    )


def _worst_condition(cp: Checkpoint) -> RiskLevel:
    assert cp.weather is not None
    return max(cp.weather.wind_level, cp.weather.rain_level, cp.weather.snow_level)


def _one_level_higher(cp: Checkpoint) -> Checkpoint:
    assert cp.risk_level is not None
    return replace(cp, risk_level=RiskLevel(cp.risk_level + 1))


def _by_rank(plan: RoutePlan, rank: int) -> int:
    return next(i for i, route in enumerate(plan.routes) if route.rank == rank)


def _swap_ranks(plan: RoutePlan, a: int, b: int) -> RoutePlan:
    swap = {a: b, b: a}
    return replace(
        plan, routes=tuple(replace(r, rank=swap.get(r.rank, r.rank)) for r in plan.routes)
    )


def raise_a_level(plan: RoutePlan) -> RoutePlan:
    at = _find(plan, lambda cp: cp.risk_level is not None and cp.risk_level < RiskLevel.NO_TRAVEL)
    return _with_checkpoint(plan, at, _one_level_higher)


def lower_a_load_raised_level(plan: RoutePlan) -> RoutePlan:
    at = _find(plan, lambda cp: cp.risk_level is not None and cp.risk_level > _worst_condition(cp))
    return _with_checkpoint(plan, at, lambda cp: replace(cp, risk_level=_worst_condition(cp)))


def move_miles_between_levels(plan: RoutePlan) -> RoutePlan:
    route = plan.routes[0]
    values = {name: float(getattr(route.miles_by_level, name)) for name in MILES_FIELDS}
    most = max(values, key=values.__getitem__)
    other = MILES_FIELDS[(MILES_FIELDS.index(most) + 1) % len(MILES_FIELDS)]
    values[most] = round(values[most] - 5, 1)
    values[other] = round(values[other] + 5, 1)
    moved = MilesByLevel(**values, unknown=route.miles_by_level.unknown)
    return _with_route(plan, 0, replace(route, miles_by_level=moved))


def swap_ranks_2_and_3(plan: RoutePlan) -> RoutePlan:
    return _swap_ranks(plan, 2, 3)


def point_an_hour_at_the_wrong_checkpoint(plan: RoutePlan) -> RoutePlan:
    return _with_hour(
        plan, 0, 2, lambda entry: replace(entry, checkpoint_index=entry.checkpoint_index + 1)
    )


def give_an_eta_an_offset(plan: RoutePlan) -> RoutePlan:
    return _with_checkpoint(plan, (0, 1), lambda cp: replace(cp, eta=cp.eta.astimezone(CENTRAL)))


def give_an_eta_a_fraction_of_a_second(plan: RoutePlan) -> RoutePlan:
    shift = timedelta(milliseconds=400)
    return _with_checkpoint(plan, (0, 1), lambda cp: replace(cp, eta=cp.eta + shift))


def make_an_eta_fall(plan: RoutePlan) -> RoutePlan:
    before = plan.routes[0].checkpoints[1].eta
    return _with_checkpoint(plan, (0, 2), lambda cp: replace(cp, eta=before - timedelta(seconds=1)))


def give_the_departure_an_offset(plan: RoutePlan) -> RoutePlan:
    return replace(plan, departure_time=plan.departure_time.astimezone(CENTRAL))


def give_an_arrival_an_offset(plan: RoutePlan) -> RoutePlan:
    route = plan.routes[0]
    return _with_route(plan, 0, replace(route, arrival_time=route.arrival_time.astimezone(CENTRAL)))


def inflate_available_hours(plan: RoutePlan) -> RoutePlan:
    heatmap = replace(plan.heatmap, available_hours=plan.heatmap.available_hours + 1)
    return replace(plan, heatmap=heatmap)


def change_the_status(plan: RoutePlan) -> RoutePlan:
    status = (
        RecommendationStatus.PROVISIONAL
        if plan.recommendation.status is RecommendationStatus.RECOMMENDED
        else RecommendationStatus.RECOMMENDED
    )
    return replace(plan, recommendation=replace(plan.recommendation, status=status))


def _hour_zero_reads(weather: Weather, level: RiskLevel) -> Callable[[RoutePlan], RoutePlan]:
    """Hour 0 of route A given this weather and level; hours count towards no miles or rank."""

    def tamper(plan: RoutePlan) -> RoutePlan:
        return _with_hour(
            plan, 0, 0, lambda entry: replace(entry, weather=weather, risk_level=level)
        )

    return tamper


L, M, H, S, N = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)
label_25_mph_low = _hour_zero_reads(Weather(25.0, None, 0.0, 0.0, L, L, L), L)
label_rain_025_moderate = _hour_zero_reads(Weather(5.0, None, 0.25, 0.0, L, M, L), M)
label_snow_10_moderate = _hour_zero_reads(Weather(5.0, None, 0.0, 1.0, L, L, M), M)


def nudge_an_average(plan: RoutePlan) -> RoutePlan:
    index = _by_rank(plan, 3)
    route = plan.routes[index]
    assert route.average_risk is not None
    nudged = replace(route, average_risk=round(route.average_risk + 0.01, 2))
    return _with_route(plan, index, nudged)


def report_a_tiny_stretch_as_zero(plan: RoutePlan) -> RoutePlan:
    route = plan.routes[0]
    miles = replace(route.miles_by_level, no_travel=0.0)
    return _with_route(plan, 0, replace(route, miles_by_level=miles))


def recommend_on_rounded_miles(plan: RoutePlan) -> RoutePlan:
    status = RecommendationStatus.RECOMMENDED
    hidden = report_a_tiny_stretch_as_zero(plan)
    return replace(hidden, recommendation=replace(hidden.recommendation, status=status))


# Tests


@pytest.mark.parametrize(
    "build",
    [
        three_routes,
        tiny_no_travel_stretch,
        no_forecast_beside_a_calm_route,
        severe_against_high,
        truck_on_a_stretch_boundary,
    ],
    ids=[
        "three-routes",
        "tiny-no-travel-stretch",
        "no-forecast-beside-calm",
        "severe-vs-high",
        "truck-on-a-boundary",
    ],
)
def test_an_untouched_plan_has_no_problems(build: Callable[[], RoutePlan]) -> None:
    assert check_plan_invariants(build()) == []


def test_the_three_route_plan_has_what_the_tampering_needs() -> None:
    plan = three_routes()

    assert len(plan.routes) == 3
    assert 0 < plan.heatmap.available_hours < SLIDER_HOURS
    assert not plan.routes[0].hourly[2].arrived
    assert all(route.average_risk is not None for route in plan.routes)
    assert _find(
        plan, lambda cp: cp.risk_level is not None and cp.risk_level > _worst_condition(cp)
    )


@pytest.mark.parametrize(
    ("tamper", "expected"),
    [
        (raise_a_level, "should be"),
        (lower_a_load_raised_level, "should be"),
        (move_miles_between_levels, "but its stretches add up to"),
        (swap_ranks_2_and_3, "is not ahead of rank 3"),
        (point_an_hour_at_the_wrong_checkpoint, "hour 2: checkpoint_index"),
        (give_an_eta_an_offset, "checkpoint 1: ETA is not UTC"),
        (give_an_eta_a_fraction_of_a_second, "checkpoint 1: ETA has a fractional second"),
        (make_an_eta_fall, "checkpoints 1-2: ETA falls"),
        (give_the_departure_an_offset, "departure_time is not UTC"),
        (give_an_arrival_an_offset, "arrival_time is not UTC"),
        (inflate_available_hours, "available_hours is"),
        (change_the_status, "but the best route's checkpoints give"),
        (label_25_mph_low, "hour 0: wind_level LOW should be MODERATE"),
        (label_25_mph_low, "hour 0: risk_level LOW should be MODERATE"),
        (label_rain_025_moderate, "hour 0: rain_level MODERATE should be HIGH"),
        (label_snow_10_moderate, "hour 0: snow_level MODERATE should be HIGH"),
        (nudge_an_average, "average_risk is"),
    ],
    ids=[
        "level-raised",
        "load-raised-level-lowered",
        "miles-moved",
        "ranks-2-and-3-swapped",
        "wrong-checkpoint-index",
        "eta-not-utc",
        "eta-fraction",
        "eta-falls",
        "departure-not-utc",
        "arrival-not-utc",
        "available-hours-inflated",
        "wrong-status",
        "wind-25-labelled-low",
        "wind-25-level-from-its-band",
        "rain-0.25-labelled-moderate",
        "snow-1.0-labelled-moderate",
        "average-off-by-a-hundredth",
    ],
)
def test_a_tampered_three_route_plan_is_reported(
    tamper: Callable[[RoutePlan], RoutePlan], expected: str
) -> None:
    problems = check_plan_invariants(tamper(three_routes()))

    assert any(expected in problem for problem in problems), problems


def test_checkpoints_at_10_miles_labelled_a_50_mile_interval_are_reported() -> None:
    plan = plan_with(chicago_fakes(), interval=CheckpointInterval.MILES_10)
    relabelled = replace(plan, checkpoint_interval_miles=CheckpointInterval.MILES_50)

    problems = check_plan_invariants(relabelled)

    expected = "checkpoint 1: mile 10.00 is not 1 x 50 mi"
    assert any(expected in problem for problem in problems), problems


def test_the_severe_against_high_plan_puts_severe_miles_last() -> None:
    plan = severe_against_high()

    a, b, c = plan.routes
    assert (a.miles_by_level.severe > 0, a.miles_by_level.high) == (True, 0.0)
    assert (b.miles_by_level.severe, b.miles_by_level.high > 0) == (0.0, True)
    assert [a.rank, b.rank, c.rank] == [3, 2, 1]


def test_fewer_severe_miles_outrank_fewer_high_miles() -> None:
    # A, now rank 2, has fewer High miles than B but more Severe; Severe is compared first.
    problems = check_plan_invariants(_swap_ranks(severe_against_high(), 2, 3))

    expected = "rank 2 (A) is not ahead of rank 3 (B) on severe_miles"
    assert any(expected in problem for problem in problems), problems


def test_a_tiny_no_travel_stretch_reported_as_zero_is_caught() -> None:
    problems = check_plan_invariants(report_a_tiny_stretch_as_zero(tiny_no_travel_stretch()))

    assert any("miles_by_level.no_travel is 0.0" in problem for problem in problems), problems


def test_the_status_is_judged_from_checkpoints_not_rounded_miles() -> None:
    problems = check_plan_invariants(recommend_on_rounded_miles(tiny_no_travel_stretch()))

    expected = "status is recommended, but the best route's checkpoints give no_clear_route"
    assert any(expected in problem for problem in problems), problems


def test_a_route_with_no_forecast_ranks_after_one_with_an_average() -> None:
    plan = no_forecast_beside_a_calm_route()

    assert [route.rank for route in plan.routes] == [2, 1]
    assert plan.recommendation.decided_by is DecidedBy.AVERAGE_RISK
    assert [route.average_risk for route in plan.routes] == [None, 0.0]


def test_a_route_with_no_forecast_ranked_first_on_average_risk_is_reported() -> None:
    problems = check_plan_invariants(_swap_ranks(no_forecast_beside_a_calm_route(), 1, 2))

    expected = "rank 1 (A) is not ahead of rank 2 (B) on average_risk"
    assert any(expected in problem for problem in problems), problems


def test_two_checkpoints_may_share_an_eta() -> None:
    # Ends metres past a mark, and the router's last two points share one timestamp.
    points = straight_points(start=START, bearing_deg=30.0, miles=100.0005, count=201)
    times = [0.0]
    for a, b in itertools.pairwise(points[:-1]):
        times.append(times[-1] + haversine_miles(a, b) / 60 * 3600)
    times.append(times[-1])
    route = provider_route(SyntheticRoute(tuple(points), tuple(times)))

    plan = plan_over([route], steady_weather(), interval=CheckpointInterval.MILES_10)

    cps = plan.routes[0].checkpoints
    assert cps[-2].eta == cps[-1].eta
    assert check_plan_invariants(plan) == []


def test_a_truck_on_a_stretch_boundary_belongs_to_the_later_checkpoint() -> None:
    plan = truck_on_a_stretch_boundary()

    route = plan.routes[0]
    assert route.hourly[1].mile == route.checkpoints[0].span_end_mile
    assert route.hourly[1].checkpoint_index == 1


def test_a_truck_on_a_stretch_boundary_given_the_earlier_checkpoint_is_reported() -> None:
    plan = truck_on_a_stretch_boundary()
    earlier = _with_hour(plan, 0, 1, lambda entry: replace(entry, checkpoint_index=0))

    problems = check_plan_invariants(earlier)

    assert any("hour 1: checkpoint_index 0 should be 1" in problem for problem in problems)


@pytest.mark.parametrize(
    ("wind_mph", "load_lb", "level"),
    [
        (55.0, 1, RiskLevel.NO_TRAVEL),
        (54.9, 30_000, RiskLevel.SEVERE),
        (54.9, 30_001, RiskLevel.NO_TRAVEL),
        (45.0, 30_000, RiskLevel.SEVERE),
        (45.0, 30_001, RiskLevel.NO_TRAVEL),
        (44.9, 40_000, RiskLevel.HIGH),
        (44.9, 40_001, RiskLevel.SEVERE),
        (35.0, 40_000, RiskLevel.HIGH),
        (35.0, 40_001, RiskLevel.SEVERE),
        (34.9, 40_001, RiskLevel.MODERATE),
    ],
    ids=lambda v: str(v),
)
def test_a_plan_at_a_load_rule_edge_has_no_problems(
    wind_mph: float, load_lb: int, level: RiskLevel
) -> None:
    sample = WeatherSample(wind_mph=wind_mph, gust_mph=None, rain_in_hr=0.0, snow_in_hr=0.0)

    plan = short_route_in(sample, load_lb=load_lb)

    assert {cp.risk_level for cp in plan.routes[0].checkpoints} == {level}
    assert check_plan_invariants(plan) == []


# Both sides of every band edge; rates have 3 decimals, as the fake weather reports them.
BAND_EDGES = [
    ("wind", 24.9, L),
    ("wind", 25.0, M),
    ("wind", 34.9, M),
    ("wind", 35.0, H),
    ("wind", 44.9, H),
    ("wind", 45.0, S),
    ("wind", 54.9, S),
    ("wind", 55.0, N),
    ("rain", 0.099, L),
    ("rain", 0.1, M),
    ("rain", 0.249, M),
    ("rain", 0.25, H),
    ("rain", 0.499, H),
    ("rain", 0.5, S),
    ("rain", 1.0, S),
    ("rain", 1.001, N),
    ("snow", 0.499, L),
    ("snow", 0.5, M),
    ("snow", 0.999, M),
    ("snow", 1.0, H),
    ("snow", 1.999, H),
    ("snow", 2.0, S),
    ("snow", 3.0, S),
    ("snow", 3.001, N),
]


@pytest.mark.parametrize(
    ("condition", "value", "level"), BAND_EDGES, ids=[f"{c}-{v}" for c, v, _ in BAND_EDGES]
)
def test_a_plan_at_a_band_edge_has_no_problems(
    condition: str, value: float, level: RiskLevel
) -> None:
    sample = WeatherSample(
        wind_mph=value if condition == "wind" else 5.0,
        gust_mph=None,
        rain_in_hr=value if condition == "rain" else 0.0,
        snow_in_hr=value if condition == "snow" else 0.0,
    )

    plan = short_route_in(sample, load_lb=25_000)

    assert {cp.risk_level for cp in plan.routes[0].checkpoints} == {level}
    assert check_plan_invariants(plan) == []
