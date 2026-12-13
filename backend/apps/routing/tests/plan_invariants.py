"""Checks every RoutePlan must pass, restated from the rules; returns problems, [] when sound."""

import itertools
import math
from datetime import datetime, timedelta

from apps.routing.domain.plan import (
    MAX_HEAT_CELLS,
    MAX_ROUTES,
    SLIDER_HOURS,
    Checkpoint,
    DecidedBy,
    Heatmap,
    RecommendationStatus,
    RouteOption,
    RoutePlan,
    TruckHour,
    Weather,
)
from apps.routing.domain.risk import RiskLevel

MILE_TOLERANCE = 1e-6
# Miles are reported to 0.1, and a stretch that exists is never reported below 0.1.
SMALLEST_REPORTED_MILES = 0.1
HALF_A_TENTH = 0.05
# Five values within 0.05 of their stretches, and one stretch under 0.05 mi reported as 0.1.
MILES_SUM_TOLERANCE = 5 * HALF_A_TENTH + SMALLEST_REPORTED_MILES + MILE_TOLERANCE
ROUTE_IDS = "ABC"
# The README's risk table as (upper edge, edge included, level); above the last is No Travel.
WIND_MPH_BANDS = (
    (25.0, False, RiskLevel.LOW),
    (35.0, False, RiskLevel.MODERATE),
    (45.0, False, RiskLevel.HIGH),
    (55.0, False, RiskLevel.SEVERE),
)
RAIN_IN_HR_BANDS = (
    (0.10, False, RiskLevel.LOW),
    (0.25, False, RiskLevel.MODERATE),
    (0.50, False, RiskLevel.HIGH),
    (1.00, True, RiskLevel.SEVERE),
)
SNOW_IN_HR_BANDS = (
    (0.5, False, RiskLevel.LOW),
    (1.0, False, RiskLevel.MODERATE),
    (2.0, False, RiskLevel.HIGH),
    (3.0, True, RiskLevel.SEVERE),
)
# The load rules: wind from (mph), wind below (mph), load over (lb), level at least.
LOAD_RULES = (
    (55.0, math.inf, 0, RiskLevel.NO_TRAVEL),
    (45.0, 55.0, 30_000, RiskLevel.NO_TRAVEL),
    (35.0, 45.0, 40_000, RiskLevel.SEVERE),
)
# The average is reported to 0.01.
HALF_A_HUNDREDTH = 0.005
# The ranking criteria in the order the rules compare them.
CRITERIA = (
    DecidedBy.NO_TRAVEL_MILES,
    DecidedBy.SEVERE_MILES,
    DecidedBy.HIGH_MILES,
    DecidedBy.AVERAGE_RISK,
    DecidedBy.TRAVEL_TIME,
    DecidedBy.PROVIDER_ORDER,
)
MILES_FIELDS: dict[RiskLevel | None, str] = {
    RiskLevel.LOW: "low",
    RiskLevel.MODERATE: "moderate",
    RiskLevel.HIGH: "high",
    RiskLevel.SEVERE: "severe",
    RiskLevel.NO_TRAVEL: "no_travel",
    None: "unknown",
}


def check_plan_invariants(plan: RoutePlan) -> list[str]:
    problems: list[str] = []
    if not 1 <= len(plan.routes) <= MAX_ROUTES:
        problems.append(f"plan has {len(plan.routes)} routes; expected 1 to {MAX_ROUTES}")
    problems.extend(_utc_problems(plan.departure_time, "departure_time"))
    for position, route in enumerate(plan.routes):
        if route.id != ROUTE_IDS[position : position + 1]:
            problems.append(f"route at position {position} has id {route.id!r}")
        problems.extend(f"route {route.id}: {p}" for p in _route_problems(plan, route))
    problems.extend(_recommendation_problems(plan))
    problems.extend(_heatmap_problems(plan.heatmap))
    return problems


def _rounded(value: float, digits: int) -> bool:
    return math.isclose(value, round(value, digits), abs_tol=1e-9)


def _close(a: float, b: float) -> bool:
    return math.isclose(a, b, abs_tol=MILE_TOLERANCE)


def _utc_problems(moment: datetime, where: str) -> list[str]:
    return [] if moment.utcoffset() == timedelta(0) else [f"{where} is not UTC"]


def _band(value: float, bands: tuple[tuple[float, bool, RiskLevel], ...]) -> RiskLevel:
    return next(
        (level for edge, included, level in bands if value < edge or (included and value == edge)),
        RiskLevel.NO_TRAVEL,
    )


def _condition_levels(weather: Weather) -> dict[str, tuple[float, RiskLevel, RiskLevel]]:
    """Each condition's value, the level it is labelled with, and the level its band gives."""
    return {
        "wind_level": (
            weather.wind_mph,
            weather.wind_level,
            _band(weather.wind_mph, WIND_MPH_BANDS),
        ),
        "rain_level": (
            weather.rain_in_hr,
            weather.rain_level,
            _band(weather.rain_in_hr, RAIN_IN_HR_BANDS),
        ),
        "snow_level": (
            weather.snow_in_hr,
            weather.snow_level,
            _band(weather.snow_in_hr, SNOW_IN_HR_BANDS),
        ),
    }


def _expected_level(weather: Weather, load_lb: int) -> RiskLevel:
    """The worst band, raised by any load rule the wind and load meet."""
    worst = max(banded for _, _, banded in _condition_levels(weather).values())
    raised = [
        level
        for wind_from, wind_below, load_over, level in LOAD_RULES
        if wind_from <= weather.wind_mph < wind_below and load_lb > load_over
    ]
    return max([worst, *raised])


def _level_problems(
    weather: Weather | None, level: RiskLevel | None, load_lb: int, where: str
) -> list[str]:
    if (weather is None) != (level is None):
        return [f"{where}: weather and risk_level must both be null or both be set"]
    problems: list[str] = []
    if weather is not None and level is not None:
        for name, (value, labelled, banded) in _condition_levels(weather).items():
            if labelled is not banded:
                problems.append(
                    f"{where}: {name} {labelled.name} should be {banded.name} for {value}"
                )
        expected = _expected_level(weather, load_lb)
        if level is not expected:
            problems.append(f"{where}: risk_level {level.name} should be {expected.name}")
    return problems


def _reports(total: float, reported: float) -> bool:
    """Whether reported is the stretches' total to 0.1, and never 0 when a stretch exists."""
    if total <= 0:
        return reported == 0
    if total < SMALLEST_REPORTED_MILES:
        return math.isclose(reported, SMALLEST_REPORTED_MILES)
    return abs(reported - total) <= HALF_A_TENTH + MILE_TOLERANCE


def _miles_problems(route: RouteOption) -> list[str]:
    totals = dict.fromkeys(MILES_FIELDS.values(), 0.0)
    for cp in route.checkpoints:
        totals[MILES_FIELDS[cp.risk_level]] += cp.span_end_mile - cp.span_start_mile
    problems: list[str] = []
    for name, total in totals.items():
        reported = getattr(route.miles_by_level, name)
        if not _reports(total, reported):
            problems.append(
                f"miles_by_level.{name} is {reported}, but its stretches add up to {total:.3f} mi"
            )
    return problems


def _average_problems(route: RouteOption) -> list[str]:
    known = [
        (cp.span_end_mile - cp.span_start_mile, int(cp.risk_level))
        for cp in route.checkpoints
        if cp.risk_level is not None
    ]
    miles = sum(span for span, _ in known)
    if route.average_risk is None or miles <= 0:
        return []
    average = sum(span * level for span, level in known) / miles
    if abs(route.average_risk - average) > HALF_A_HUNDREDTH + 1e-9:
        return [f"average_risk is {route.average_risk}, but its stretches give {average:.4f}"]
    return []


def _route_problems(plan: RoutePlan, route: RouteOption) -> list[str]:
    problems: list[str] = []
    cps = route.checkpoints
    if len(route.geometry) < 2:
        problems.append("geometry has fewer than 2 points")
    problems.extend(_utc_problems(route.arrival_time, "arrival_time"))
    if route.arrival_time != plan.departure_time + timedelta(seconds=route.travel_time_s):
        problems.append("arrival_time is not departure + travel_time_s")
    if len(cps) < 2:
        return [*problems, "fewer than 2 checkpoints"]
    problems.extend(_checkpoint_problems(plan, route, cps))
    problems.extend(_hourly_problems(route, route.hourly, plan.load_weight_lb))

    levels = route.miles_by_level
    # Ranking compares miles at 0.1 and averages at 0.01, so the domain hands them over rounded.
    for name in MILES_FIELDS.values():
        if not _rounded(getattr(levels, name), 1):
            problems.append(f"miles_by_level.{name} is not rounded to 0.1")
    if route.average_risk is not None and not _rounded(route.average_risk, 2):
        problems.append("average_risk is not rounded to 0.01")
    problems.extend(_miles_problems(route))
    problems.extend(_average_problems(route))
    total = levels.low + levels.moderate + levels.high + levels.severe + levels.no_travel
    if abs(total + levels.unknown - route.distance_miles) > MILES_SUM_TOLERANCE:
        problems.append(
            f"miles_by_level sums to {total + levels.unknown:.2f}, not {route.distance_miles:.2f}"
        )
    has_forecast = any(cp.risk_level is not None for cp in cps)
    if (route.average_risk is None) == has_forecast:
        problems.append("average_risk must be null exactly when no checkpoint has a forecast")
    if route.average_risk is not None and not 0 <= route.average_risk <= int(RiskLevel.NO_TRAVEL):
        problems.append(f"average_risk {route.average_risk} is outside 0-4")
    return problems


def _checkpoint_problems(
    plan: RoutePlan, route: RouteOption, cps: tuple[Checkpoint, ...]
) -> list[str]:
    problems: list[str] = []
    first, last = cps[0], cps[-1]
    if first.mile != 0 or first.span_start_mile != 0 or first.geometry_start != 0:
        problems.append("first checkpoint must sit at mile 0 with span and geometry starting at 0")
    if first.eta != plan.departure_time:
        problems.append("first checkpoint ETA is not the departure time")
    if not _close(last.mile, route.distance_miles) or not _close(
        last.span_end_mile, route.distance_miles
    ):
        problems.append("last checkpoint and its span must end at distance_miles")
    if last.geometry_end != len(route.geometry) - 1:
        problems.append("last span must end at the last geometry index")
    if last.eta != route.arrival_time:
        problems.append("last checkpoint ETA is not the arrival time")
    interval = int(plan.checkpoint_interval_miles)
    for i, cp in enumerate(cps):
        where = f"checkpoint {i}"
        if i < len(cps) - 1 and not _close(cp.mile, i * interval):
            problems.append(f"{where}: mile {cp.mile:.2f} is not {i} x {interval} mi")
        if not cp.span_start_mile <= cp.mile <= cp.span_end_mile:
            problems.append(f"{where}: mile {cp.mile} lies outside its span")
        if cp.span_start_mile >= cp.span_end_mile:
            problems.append(f"{where}: span is empty")
        if cp.geometry_end <= cp.geometry_start:
            problems.append(f"{where}: span has fewer than 2 geometry points")
        if not 0 <= cp.geometry_start < len(route.geometry) or cp.geometry_end >= len(
            route.geometry
        ):
            problems.append(f"{where}: geometry indices out of range")
        problems.extend(_utc_problems(cp.eta, f"{where}: ETA"))
        if cp.eta.microsecond != 0:
            problems.append(f"{where}: ETA has a fractional second")
        problems.extend(_level_problems(cp.weather, cp.risk_level, plan.load_weight_lb, where))
    for i, (cp, after) in enumerate(itertools.pairwise(cps)):
        where = f"checkpoints {i}-{i + 1}"
        if not _close(cp.span_end_mile, after.span_start_mile):
            problems.append(f"{where}: spans leave a gap or overlap")
        if cp.geometry_end != after.geometry_start:
            problems.append(f"{where}: spans do not share their boundary geometry index")
        # Equal is allowed: a route can end metres past a mark with no time left to drive.
        if after.eta < cp.eta:
            problems.append(f"{where}: ETA falls")
        if not 0 < after.mile - cp.mile <= plan.checkpoint_interval_miles + MILE_TOLERANCE:
            problems.append(f"{where}: spacing {after.mile - cp.mile:.2f} mi breaks the interval")
    return problems


def _holding(cps: tuple[Checkpoint, ...], mile: float) -> int:
    """The checkpoint whose stretch holds mile; on a shared boundary, the later one."""
    return max((i for i, cp in enumerate(cps) if cp.span_start_mile <= mile), default=0)


def _hourly_problems(route: RouteOption, hourly: tuple[TruckHour, ...], load_lb: int) -> list[str]:
    problems: list[str] = []
    if len(hourly) != SLIDER_HOURS:
        return [f"hourly has {len(hourly)} entries, not {SLIDER_HOURS}"]
    cps = route.checkpoints
    previous_mile = 0.0
    for hour, entry in enumerate(hourly):
        where = f"hour {hour}"
        if entry.arrived != (hour * 3600 >= route.travel_time_s):
            problems.append(f"{where}: arrived disagrees with travel_time_s")
        if (
            not 0 <= entry.mile <= route.distance_miles + MILE_TOLERANCE
            or entry.mile < previous_mile
        ):
            problems.append(f"{where}: mile {entry.mile} is out of range or moves backwards")
        if entry.arrived and not _close(entry.mile, route.distance_miles):
            problems.append(f"{where}: an arrived truck must be at the destination")
        expected = len(cps) - 1 if entry.arrived else _holding(cps, entry.mile)
        if entry.checkpoint_index != expected:
            problems.append(
                f"{where}: checkpoint_index {entry.checkpoint_index} should be {expected}, "
                f"whose stretch holds mile {entry.mile:.2f}"
            )
        problems.extend(_level_problems(entry.weather, entry.risk_level, load_lb, where))
        previous_mile = entry.mile
    return problems


def _criterion(route: RouteOption, position: int, criterion: DecidedBy) -> float | None:
    values: dict[DecidedBy, float | None] = {
        DecidedBy.NO_TRAVEL_MILES: route.miles_by_level.no_travel,
        DecidedBy.SEVERE_MILES: route.miles_by_level.severe,
        DecidedBy.HIGH_MILES: route.miles_by_level.high,
        DecidedBy.AVERAGE_RISK: route.average_risk,
        DecidedBy.TRAVEL_TIME: float(route.travel_time_s),
        DecidedBy.PROVIDER_ORDER: float(position),
    }
    return values[criterion]


def _first_difference(
    a: RouteOption, a_position: int, b: RouteOption, b_position: int
) -> DecidedBy | None:
    return next(
        (c for c in CRITERIA if _criterion(a, a_position, c) != _criterion(b, b_position, c)),
        None,
    )


def _ahead(a: float | None, b: float | None) -> bool:
    # A route with no average risk (no forecast at all) sorts after every route that has one.
    return a is not None and (b is None or a < b)


def _expected_status(route: RouteOption) -> RecommendationStatus:
    """No Travel on any stretch first, then any checkpoint with no forecast."""
    cps = route.checkpoints
    if any(
        cp.risk_level is RiskLevel.NO_TRAVEL and cp.span_end_mile > cp.span_start_mile for cp in cps
    ):
        return RecommendationStatus.NO_CLEAR_ROUTE
    if any(cp.risk_level is None for cp in cps):
        return RecommendationStatus.PROVISIONAL
    return RecommendationStatus.RECOMMENDED


def _recommendation_problems(plan: RoutePlan) -> list[str]:
    rec, routes = plan.recommendation, plan.routes
    problems: list[str] = []
    if sorted(r.rank for r in routes) != list(range(1, len(routes) + 1)):
        return [f"ranks {[r.rank for r in routes]} are not a permutation of 1..{len(routes)}"]
    position = {r.id: i + 1 for i, r in enumerate(routes)}
    by_rank = sorted(routes, key=lambda r: r.rank)
    best = by_rank[0]
    if rec.route_id != best.id:
        problems.append(f"recommendation.route_id {rec.route_id} is not the rank-1 route {best.id}")

    expected_status = _expected_status(best)
    if rec.status != expected_status:
        problems.append(
            f"status is {rec.status}, but the best route's checkpoints give {expected_status}"
        )

    fastest = min(routes, key=lambda r: r.travel_time_s)
    if rec.fastest_route_id != fastest.id:
        problems.append(f"fastest_route_id {rec.fastest_route_id} is not {fastest.id}")
    if rec.extra_travel_time_s != best.travel_time_s - fastest.travel_time_s:
        problems.append("extra_travel_time_s is not the best route's time minus the fastest's")

    for ahead, behind in itertools.pairwise(by_rank):
        a_pos, b_pos = position[ahead.id], position[behind.id]
        criterion = _first_difference(ahead, a_pos, behind, b_pos)
        if criterion is not None and not _ahead(
            _criterion(ahead, a_pos, criterion), _criterion(behind, b_pos, criterion)
        ):
            problems.append(
                f"rank {ahead.rank} ({ahead.id}) is not ahead of rank {behind.rank} "
                f"({behind.id}) on {criterion}"
            )

    if len(by_rank) == 1:
        if (rec.decided_by, rec.runner_up_route_id, rec.winner_value, rec.runner_up_value) != (
            None,
            None,
            None,
            None,
        ):
            problems.append("a single route must have null decided_by, runner-up and values")
        return problems

    runner_up = by_rank[1]
    if rec.runner_up_route_id != runner_up.id:
        problems.append(
            f"runner_up_route_id {rec.runner_up_route_id} is not rank 2 ({runner_up.id})"
        )
    best_pos, runner_pos = position[best.id], position[runner_up.id]
    deciding = _first_difference(best, best_pos, runner_up, runner_pos)
    if rec.decided_by != deciding:
        problems.append(
            f"decided_by is {rec.decided_by}, but the first differing criterion is {deciding}"
        )
    if rec.decided_by is not None:
        winner = _criterion(best, best_pos, rec.decided_by)
        runner = _criterion(runner_up, runner_pos, rec.decided_by)
        if (rec.winner_value, rec.runner_up_value) != (winner, runner):
            problems.append("winner_value and runner_up_value do not match the routes")
    return problems


def _heatmap_problems(heatmap: Heatmap) -> list[str]:
    problems: list[str] = []
    if len(heatmap.cells) > MAX_HEAT_CELLS:
        problems.append(f"{len(heatmap.cells)} heat cells exceed {MAX_HEAT_CELLS}")
    for i, cell in enumerate(heatmap.cells):
        if len(cell.levels) != SLIDER_HOURS:
            problems.append(f"cell {i}: levels has {len(cell.levels)} entries, not {SLIDER_HOURS}")
        if not 0 < cell.fade <= 1:
            problems.append(f"cell {i}: fade {cell.fade} is outside (0, 1]")
    expected_hours = max(
        (
            hour + 1
            for cell in heatmap.cells
            for hour, level in enumerate(cell.levels)
            if level is not None
        ),
        default=0,
    )
    if heatmap.available_hours != expected_hours:
        problems.append(
            f"available_hours is {heatmap.available_hours}, not {expected_hours}, "
            "one past the last hour any cell has a level"
        )
    return problems
