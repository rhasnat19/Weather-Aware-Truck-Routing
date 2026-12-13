from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from apps.routing.domain.plan import DecidedBy, MilesByLevel, Recommendation, RecommendationStatus
from apps.routing.domain.risk import RiskLevel

# Ranking compares miles at 0.1 and the average at 0.01, the values the API shows.
MILES_DIGITS = 1
AVERAGE_DIGITS = 2
SMALLEST_REPORTED_MILES = 0.1


@dataclass(frozen=True, slots=True)
class RiskSummary:
    miles_by_level: MilesByLevel
    average_risk: float | None


def reported_miles(total: float) -> float:
    """Miles rounded to 0.1; a stretch that exists is never reported as zero."""
    if total <= 0:
        return 0.0
    return max(round(total, MILES_DIGITS), SMALLEST_REPORTED_MILES)


def summarize_risk(spans: Iterable[tuple[float, RiskLevel | None]]) -> RiskSummary:
    """Miles per level and average risk from (span miles, level); None is unknown miles."""
    totals = dict.fromkeys(RiskLevel, 0.0)
    unknown = weighted = known = 0.0
    for miles, level in spans:
        if level is None:
            unknown += miles
        else:
            totals[level] += miles
            weighted += int(level) * miles
            known += miles
    miles_by_level = MilesByLevel(
        low=reported_miles(totals[RiskLevel.LOW]),
        moderate=reported_miles(totals[RiskLevel.MODERATE]),
        high=reported_miles(totals[RiskLevel.HIGH]),
        severe=reported_miles(totals[RiskLevel.SEVERE]),
        no_travel=reported_miles(totals[RiskLevel.NO_TRAVEL]),
        unknown=reported_miles(unknown),
    )
    average = round(weighted / known, AVERAGE_DIGITS) if known > 0 else None
    return RiskSummary(miles_by_level=miles_by_level, average_risk=average)


@dataclass(frozen=True, slots=True)
class RouteScore:
    """What ranking needs from one route, with miles and average as summarize_risk gives them."""

    route_id: str
    miles_by_level: MilesByLevel
    average_risk: float | None
    travel_time_s: int


@dataclass(frozen=True, slots=True)
class Ranking:
    """Each route's rank (1 = best) in provider order, and the verdict."""

    ranks: tuple[int, ...]
    recommendation: Recommendation


def criterion_values(score: RouteScore, *, position: int) -> dict[DecidedBy, float | None]:
    """A route's value on every ranking criterion, as reported; position is 1-based."""
    miles, average = score.miles_by_level, score.average_risk
    return {
        DecidedBy.NO_TRAVEL_MILES: round(miles.no_travel, MILES_DIGITS),
        DecidedBy.SEVERE_MILES: round(miles.severe, MILES_DIGITS),
        DecidedBy.HIGH_MILES: round(miles.high, MILES_DIGITS),
        DecidedBy.AVERAGE_RISK: None if average is None else round(average, AVERAGE_DIGITS),
        DecidedBy.TRAVEL_TIME: float(score.travel_time_s),
        DecidedBy.PROVIDER_ORDER: float(position),
    }


def _sortable(value: float | None) -> tuple[bool, float]:
    # A route with no value (no forecast at all) sorts after every route that has one.
    return (value is None, 0.0 if value is None else value)


def ranking_key(score: RouteScore, *, position: int) -> tuple[tuple[bool, float], ...]:
    """Fewest No Travel, Severe, High miles; lowest average risk; shortest time; provider order."""
    values = criterion_values(score, position=position)
    return tuple(_sortable(values[criterion]) for criterion in DecidedBy)


def recommendation_status(miles_by_level: MilesByLevel) -> RecommendationStatus:
    """No Travel miles outrank missing forecasts when judging the best route."""
    if miles_by_level.no_travel > 0:
        return RecommendationStatus.NO_CLEAR_ROUTE
    if miles_by_level.unknown > 0:
        return RecommendationStatus.PROVISIONAL
    return RecommendationStatus.RECOMMENDED


def rank_routes(routes: Sequence[RouteScore]) -> Ranking:
    """Ranks in provider order and the verdict; decided_by is where the top two first differ."""
    if not routes:
        raise ValueError("ranking needs at least one route")
    keys = [ranking_key(score, position=i + 1) for i, score in enumerate(routes)]
    order = sorted(range(len(routes)), key=keys.__getitem__)
    ranks = [0] * len(routes)
    for rank, index in enumerate(order, start=1):
        ranks[index] = rank

    best = routes[order[0]]
    fastest = min(routes, key=lambda score: score.travel_time_s)
    decided_by: DecidedBy | None = None
    winner_value = runner_up_value = None
    runner_up_id: str | None = None
    if len(order) > 1:
        first, second = order[0], order[1]
        runner_up_id = routes[second].route_id
        decided_by = next(
            criterion
            for criterion, best_key, second_key in zip(
                DecidedBy, keys[first], keys[second], strict=True
            )
            if best_key != second_key
        )
        winner_value = criterion_values(best, position=first + 1)[decided_by]
        runner_up_value = criterion_values(routes[second], position=second + 1)[decided_by]

    recommendation = Recommendation(
        route_id=best.route_id,
        status=recommendation_status(best.miles_by_level),
        decided_by=decided_by,
        winner_value=winner_value,
        runner_up_value=runner_up_value,
        runner_up_route_id=runner_up_id,
        fastest_route_id=fastest.route_id,
        extra_travel_time_s=best.travel_time_s - fastest.travel_time_s,
    )
    return Ranking(ranks=tuple(ranks), recommendation=recommendation)
