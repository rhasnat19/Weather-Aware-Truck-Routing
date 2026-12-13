from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta

import pytest

from apps.routing.domain.assessment import NoForecastReason, assess
from apps.routing.domain.plan import (
    SLIDER_HOURS,
    Checkpoint,
    CheckpointInterval,
    DecidedBy,
    Recommendation,
    RecommendationStatus,
    RouteOption,
    RoutePlan,
    TruckHour,
)
from apps.routing.domain.risk import RiskLevel, WeatherSample, classify_sample
from apps.routing.tests import sample_plans
from apps.routing.tests.plan_invariants import check_plan_invariants
from apps.routing.tests.sample_plans import (
    SAMPLE_PLANS,
    plan_no_clear_route,
    plan_provisional,
    plan_recommended,
    plan_sparse,
    plan_two_routes,
)
from apps.routing.tests.test_frontend_fixtures import render_fixture

# The frontend imports each fixture whole; past this it slows its test runs for no gain.
MAX_FIXTURE_BYTES = 100_000
NAMES = ("Via Bloomington & Springfield", "Via Champaign & Effingham", "Via Peoria & Jacksonville")


@pytest.mark.parametrize("build", SAMPLE_PLANS.values(), ids=SAMPLE_PLANS.keys())
def test_sample_plan_passes_every_invariant(build: Callable[[], RoutePlan]) -> None:
    assert check_plan_invariants(build()) == []


@pytest.mark.parametrize(("name", "build"), SAMPLE_PLANS.items(), ids=SAMPLE_PLANS.keys())
def test_sample_plan_stays_small_and_plausible(name: str, build: Callable[[], RoutePlan]) -> None:
    plan = build()

    assert plan.checkpoint_interval_miles is CheckpointInterval.MILES_25
    assert all(250 <= route.distance_miles <= 350 for route in plan.routes)
    assert all(len(route.geometry) <= 25 for route in plan.routes)
    assert len(render_fixture(name, plan).encode()) <= MAX_FIXTURE_BYTES


@pytest.mark.parametrize("build", SAMPLE_PLANS.values(), ids=SAMPLE_PLANS.keys())
def test_sample_plan_is_deterministic(build: Callable[[], RoutePlan]) -> None:
    assert build() == build()


# What each verdict panel shows; the pipeline ranks the routes, nothing here is hand-picked.
VERDICTS = {
    "planRecommended": Recommendation(
        "B", RecommendationStatus.RECOMMENDED, DecidedBy.SEVERE_MILES, 0.0, 50.0, "A", "A", 780
    ),
    "planProvisional": Recommendation(
        "A", RecommendationStatus.PROVISIONAL, DecidedBy.HIGH_MILES, 0.0, 50.0, "B", "A", 0
    ),
    "planNoClearRoute": Recommendation(
        "A", RecommendationStatus.NO_CLEAR_ROUTE, DecidedBy.NO_TRAVEL_MILES, 25.0, 50.0, "B", "A", 0
    ),
    "planTwoRoutes": Recommendation(
        "B", RecommendationStatus.RECOMMENDED, DecidedBy.AVERAGE_RISK, 0.09, 0.37, "A", "A", 780
    ),
    "planSparse": Recommendation(
        "A", RecommendationStatus.RECOMMENDED, None, None, None, None, "A", 0
    ),
}
RANKS = {
    "planRecommended": (2, 1, 3),
    "planProvisional": (1, 2, 3),
    "planNoClearRoute": (1, 2, 3),
    "planTwoRoutes": (2, 1),
    "planSparse": (1,),
}


@pytest.mark.parametrize("name", sorted(SAMPLE_PLANS))
def test_sample_plan_tells_its_story(name: str) -> None:
    plan = SAMPLE_PLANS[name]()

    assert plan.recommendation == VERDICTS[name]
    assert tuple(route.rank for route in plan.routes) == RANKS[name]
    expected_names = (None,) if name == "planSparse" else NAMES[: len(plan.routes)]
    assert tuple(route.name for route in plan.routes) == expected_names


@pytest.mark.parametrize(
    ("weather", "load_lb", "level"),
    [
        ("CALM", 42_000, RiskLevel.LOW),
        ("BREEZY", 42_000, RiskLevel.MODERATE),
        ("SHOWERS", 42_000, RiskLevel.MODERATE),
        ("LIGHT_SNOW", 42_000, RiskLevel.MODERATE),
        ("HEAVY_RAIN", 42_000, RiskLevel.HIGH),
        ("SNOW", 42_000, RiskLevel.HIGH),
        ("WINDY", 25_000, RiskLevel.HIGH),
        ("WINDY", 42_000, RiskLevel.SEVERE),
        ("GALE", 25_000, RiskLevel.SEVERE),
        ("GALE", 42_000, RiskLevel.NO_TRAVEL),
        ("STORM", 25_000, RiskLevel.NO_TRAVEL),
    ],
    ids=lambda v: v.name.lower() if isinstance(v, RiskLevel) else str(v),
)
def test_sample_weather_classifies_as_the_stories_need(
    weather: str, load_lb: int, level: RiskLevel
) -> None:
    sample = getattr(sample_plans, weather)
    assert isinstance(sample, WeatherSample)

    assessed = assess(sample, load_lb=load_lb, missing_reason=NoForecastReason.UNAVAILABLE)

    assert assessed.risk_level is level


def test_sample_weather_eases_a_step_at_a_time_to_calm() -> None:
    for weather in sample_plans.EASED:
        steps = [weather]
        while steps[-1] in sample_plans.EASED:
            steps.append(sample_plans.EASED[steps[-1]])
        levels = [classify_sample(w, load_lb=42_000).level for w in steps]

        assert steps[-1] == sample_plans.CALM
        assert levels == sorted(levels, reverse=True)


def _best(plan: RoutePlan) -> RouteOption:
    return next(route for route in plan.routes if route.rank == 1)


def test_recommended_sample_best_is_not_fastest_and_others_carry_the_hard_cases() -> None:
    plan = plan_recommended()
    best = _best(plan)

    assert len(plan.routes) == 3
    assert plan.recommendation.status is RecommendationStatus.RECOMMENDED
    assert plan.recommendation.fastest_route_id != best.id
    assert plan.recommendation.extra_travel_time_s > 0
    assert any(r.miles_by_level.no_travel > 0 for r in plan.routes if r is not best)
    assert any("with load over" in cp.reason for r in plan.routes for cp in r.checkpoints)


def test_provisional_sample_runs_past_the_forecast_horizon() -> None:
    plan = plan_provisional()
    best = _best(plan)

    assert plan.recommendation.status is RecommendationStatus.PROVISIONAL
    assert plan.heatmap.available_hours < SLIDER_HOURS
    assert best.checkpoints[0].weather is not None
    assert best.checkpoints[-1].weather is None
    assert best.miles_by_level.unknown > 0
    assert all(
        level is None
        for cell in plan.heatmap.cells
        for level in cell.levels[plan.heatmap.available_hours :]
    )


def test_no_clear_route_sample_has_no_travel_miles_on_every_route() -> None:
    plan = plan_no_clear_route()

    assert plan.recommendation.status is RecommendationStatus.NO_CLEAR_ROUTE
    assert all(route.miles_by_level.no_travel > 0 for route in plan.routes)


def test_two_routes_sample_has_two_routes() -> None:
    plan = plan_two_routes()

    assert [route.id for route in plan.routes] == ["A", "B"]
    assert plan.recommendation.runner_up_route_id is not None


def test_sparse_sample_exercises_every_nullable_field() -> None:
    plan = plan_sparse()
    (route,) = plan.routes
    stops: list[Checkpoint | TruckHour] = [*route.checkpoints, *route.hourly]

    assert route.name is None
    assert all(stop.place is None for stop in stops)
    assert all(stop.weather is not None and stop.weather.gust_mph is None for stop in stops)
    assert plan.recommendation.decided_by is None
    assert plan.recommendation.runner_up_route_id is None
    assert plan.recommendation.winner_value is None
    assert any(all(level is None for level in cell.levels) for cell in plan.heatmap.cells)
    assert any(any(level is not None for level in cell.levels) for cell in plan.heatmap.cells)


def _with_route(plan: RoutePlan, index: int, route: RouteOption) -> RoutePlan:
    routes = list(plan.routes)
    routes[index] = route
    return replace(plan, routes=tuple(routes))


def _break_span(plan: RoutePlan) -> RoutePlan:
    route = plan.routes[0]
    cps = list(route.checkpoints)
    cps[2] = replace(cps[2], span_start_mile=cps[2].span_start_mile + 1)
    return _with_route(plan, 0, replace(route, checkpoints=tuple(cps)))


def _break_geometry_share(plan: RoutePlan) -> RoutePlan:
    route = plan.routes[0]
    cps = list(route.checkpoints)
    cps[3] = replace(cps[3], geometry_start=cps[3].geometry_start + 1)
    return _with_route(plan, 0, replace(route, checkpoints=tuple(cps)))


def _break_eta(plan: RoutePlan) -> RoutePlan:
    route = plan.routes[0]
    cps = list(route.checkpoints)
    cps[4] = replace(cps[4], eta=cps[3].eta - timedelta(seconds=1))
    return _with_route(plan, 0, replace(route, checkpoints=tuple(cps)))


def _break_hourly(plan: RoutePlan) -> RoutePlan:
    route = plan.routes[0]
    return _with_route(plan, 0, replace(route, hourly=route.hourly[:-1]))


def _break_miles(plan: RoutePlan) -> RoutePlan:
    route = plan.routes[0]
    miles = replace(route.miles_by_level, low=route.miles_by_level.low + 5)
    return _with_route(plan, 0, replace(route, miles_by_level=miles))


def _break_ranks(plan: RoutePlan) -> RoutePlan:
    return _with_route(plan, 0, replace(plan.routes[0], rank=1))


def _break_status(plan: RoutePlan) -> RoutePlan:
    rec = replace(plan.recommendation, status=RecommendationStatus.PROVISIONAL)
    return replace(plan, recommendation=rec)


def _break_decided_by(plan: RoutePlan) -> RoutePlan:
    rec = replace(plan.recommendation, winner_value=1.0)
    return replace(plan, recommendation=rec)


def _break_rounding(plan: RoutePlan) -> RoutePlan:
    route = plan.routes[0]
    miles = replace(route.miles_by_level, low=route.miles_by_level.low + 0.04)
    return _with_route(plan, 0, replace(route, miles_by_level=miles, average_risk=0.833))


def _break_levels(plan: RoutePlan) -> RoutePlan:
    cells = list(plan.heatmap.cells)
    cells[0] = replace(cells[0], levels=cells[0].levels[:-1])
    return replace(plan, heatmap=replace(plan.heatmap, cells=tuple(cells)))


@pytest.mark.parametrize(
    ("corrupt", "expected"),
    [
        (_break_span, "spans leave a gap or overlap"),
        (_break_geometry_share, "do not share their boundary geometry index"),
        (_break_eta, "ETA falls"),
        (_break_hourly, "hourly has 48 entries"),
        (_break_miles, "miles_by_level sums to"),
        (_break_ranks, "are not a permutation"),
        (_break_status, "but the best route's checkpoints give"),
        (_break_decided_by, "winner_value and runner_up_value do not match"),
        (_break_rounding, "miles_by_level.low is not rounded to 0.1"),
        (_break_rounding, "average_risk is not rounded to 0.01"),
        (_break_levels, "levels has 48 entries"),
    ],
    ids=[
        "span",
        "geometry",
        "eta",
        "hourly",
        "miles",
        "ranks",
        "status",
        "values",
        "rounded-miles",
        "rounded-average",
        "levels",
    ],
)
def test_invariant_checker_reports_a_broken_plan(
    corrupt: Callable[[RoutePlan], RoutePlan], expected: str
) -> None:
    problems = check_plan_invariants(corrupt(plan_recommended()))

    assert any(expected in problem for problem in problems), problems
