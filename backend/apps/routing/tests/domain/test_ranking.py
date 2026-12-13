import random

import pytest

from apps.routing.domain.plan import DecidedBy, MilesByLevel, RecommendationStatus
from apps.routing.domain.ranking import (
    RouteScore,
    criterion_values,
    rank_routes,
    recommendation_status,
    reported_miles,
    summarize_risk,
)
from apps.routing.domain.risk import RiskLevel

L, M, H, S, N = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)


def score(
    route_id: str,
    *,
    no_travel: float = 0.0,
    severe: float = 0.0,
    high: float = 0.0,
    average: float | None = 0.5,
    time_s: int = 3_600,
    unknown: float = 0.0,
) -> RouteScore:
    miles = MilesByLevel(
        low=100.0, moderate=0.0, high=high, severe=severe, no_travel=no_travel, unknown=unknown
    )
    return RouteScore(route_id, miles, average, time_s)


def test_miles_per_level_add_up_to_the_route_length() -> None:
    spans = [(5.0, L), (10.0, M), (10.0, H), (10.0, S), (10.0, N), (10.0, None), (7.3, L)]

    miles = summarize_risk(spans).miles_by_level

    total = miles.low + miles.moderate + miles.high + miles.severe + miles.no_travel
    assert total + miles.unknown == pytest.approx(62.3)
    assert miles == MilesByLevel(
        low=12.3, moderate=10.0, high=10.0, severe=10.0, no_travel=10.0, unknown=10.0
    )


def test_unknown_miles_stay_out_of_the_average() -> None:
    summary = summarize_risk([(10.0, L), (30.0, None), (10.0, H)])

    assert summary.average_risk == 1.0
    assert summary.miles_by_level.unknown == 30.0


def test_a_route_with_no_forecast_has_no_average_and_only_unknown_miles() -> None:
    summary = summarize_risk([(5.0, None), (10.0, None), (2.5, None)])

    assert summary.average_risk is None
    assert summary.miles_by_level == MilesByLevel(
        low=0.0, moderate=0.0, high=0.0, severe=0.0, no_travel=0.0, unknown=17.5
    )


def test_a_tiny_forecast_span_still_gives_an_average() -> None:
    summary = summarize_risk([(0.03, H), (99.97, None)])

    assert summary.miles_by_level.high == 0.1
    assert summary.average_risk == 2.0


@pytest.mark.parametrize(
    ("total", "reported"),
    [(0.0, 0.0), (1e-9, 0.1), (0.04, 0.1), (0.05, 0.1), (0.06, 0.1), (0.14, 0.1), (12.04, 12.0)],
    ids=lambda v: str(v),
)
def test_a_stretch_that_exists_is_never_reported_as_zero(total: float, reported: float) -> None:
    assert reported_miles(total) == reported


def test_every_level_and_unknown_report_a_tiny_stretch_as_a_tenth() -> None:
    spans = [(100.0, L), (0.03, M), (0.03, H), (0.03, S), (0.03, N), (0.03, None)]

    miles = summarize_risk(spans).miles_by_level

    assert miles == MilesByLevel(
        low=100.0, moderate=0.1, high=0.1, severe=0.1, no_travel=0.1, unknown=0.1
    )


def test_a_tiny_no_travel_stretch_makes_the_route_rank_below_a_clean_one() -> None:
    tiny = summarize_risk([(100.04, L), (0.04, N)])
    clean = summarize_risk([(101.0, L)])
    routes = [
        RouteScore("A", tiny.miles_by_level, tiny.average_risk, 6_005),
        RouteScore("B", clean.miles_by_level, clean.average_risk, 7_272),
    ]

    ranking = rank_routes(routes)

    assert ranking.ranks == (2, 1)
    assert ranking.recommendation.decided_by is DecidedBy.NO_TRAVEL_MILES


def test_miles_round_to_a_tenth_and_the_average_to_a_hundredth() -> None:
    summary = summarize_risk([(12.04, H), (1.0, L), (2.0, M)])

    assert summary.miles_by_level.high == 12.0
    assert summary.average_risk == round((2 * 12.04 + 2.0) / 15.04, 2)


@pytest.mark.parametrize(
    ("routes", "winner", "decided_by", "values"),
    [
        (
            [score("A", no_travel=5.0, time_s=3_000), score("B", severe=40.0)],
            "B",
            DecidedBy.NO_TRAVEL_MILES,
            (0.0, 5.0),
        ),
        (
            [score("A", severe=3.0, time_s=3_000), score("B", severe=1.0, high=50.0)],
            "B",
            DecidedBy.SEVERE_MILES,
            (1.0, 3.0),
        ),
        (
            [score("A", high=8.0, time_s=3_000), score("B", high=2.5, average=2.0)],
            "B",
            DecidedBy.HIGH_MILES,
            (2.5, 8.0),
        ),
        (
            [score("A", average=1.2, time_s=3_000), score("B", average=0.8)],
            "B",
            DecidedBy.AVERAGE_RISK,
            (0.8, 1.2),
        ),
        (
            [score("A", time_s=4_000), score("B", time_s=3_600)],
            "B",
            DecidedBy.TRAVEL_TIME,
            (3_600.0, 4_000.0),
        ),
        ([score("A"), score("B")], "A", DecidedBy.PROVIDER_ORDER, (1.0, 2.0)),
    ],
    ids=["no-travel", "severe", "high", "average", "travel-time", "provider-order"],
)
def test_each_criterion_decides_in_turn(
    routes: list[RouteScore],
    winner: str,
    decided_by: DecidedBy,
    values: tuple[float, float],
) -> None:
    recommendation = rank_routes(routes).recommendation

    assert recommendation.route_id == winner
    assert recommendation.decided_by is decided_by
    assert (recommendation.winner_value, recommendation.runner_up_value) == values


def test_miles_closer_than_a_tenth_tie_and_the_next_criterion_decides() -> None:
    routes = [score("A", severe=12.04, high=6.0), score("B", severe=12.01, high=4.0)]

    recommendation = rank_routes(routes).recommendation

    assert (recommendation.route_id, recommendation.decided_by) == ("B", DecidedBy.HIGH_MILES)


def test_averages_closer_than_a_hundredth_tie_and_travel_time_decides() -> None:
    routes = [score("A", average=1.234, time_s=3_000), score("B", average=1.231, time_s=3_100)]

    recommendation = rank_routes(routes).recommendation

    assert (recommendation.route_id, recommendation.decided_by) == ("A", DecidedBy.TRAVEL_TIME)


def test_any_no_travel_miles_rank_below_every_route_without_them() -> None:
    routes = [
        score("A", no_travel=0.5, average=0.6, time_s=2_000),
        score("B", severe=80.0, average=3.0, time_s=5_000),
        score("C", severe=20.0, average=2.0, time_s=6_000),
    ]

    assert rank_routes(routes).ranks == (3, 2, 1)


def test_a_route_with_no_average_sorts_after_one_with_any_average() -> None:
    routes = [score("A", average=None, unknown=100.0, time_s=3_000), score("B", average=3.5)]

    recommendation = rank_routes(routes).recommendation

    assert (recommendation.route_id, recommendation.decided_by) == ("B", DecidedBy.AVERAGE_RISK)
    assert (recommendation.winner_value, recommendation.runner_up_value) == (3.5, None)


def test_two_routes_with_no_average_fall_through_to_travel_time() -> None:
    routes = [score("A", average=None, time_s=3_000), score("B", average=None, time_s=2_900)]

    recommendation = rank_routes(routes).recommendation

    assert (recommendation.route_id, recommendation.decided_by) == ("B", DecidedBy.TRAVEL_TIME)


def test_a_single_route_has_no_runner_up_or_deciding_criterion() -> None:
    ranking = rank_routes([score("A", time_s=7_200)])

    assert ranking.ranks == (1,)
    recommendation = ranking.recommendation
    assert recommendation.route_id == "A"
    assert recommendation.decided_by is None
    assert (recommendation.winner_value, recommendation.runner_up_value) == (None, None)
    assert recommendation.runner_up_route_id is None
    assert (recommendation.fastest_route_id, recommendation.extra_travel_time_s) == ("A", 0)


def test_two_routes_name_the_runner_up_and_the_extra_time_over_the_fastest() -> None:
    ranking = rank_routes([score("A", high=10.0, time_s=3_000), score("B", time_s=3_300)])

    recommendation = ranking.recommendation
    assert ranking.ranks == (2, 1)
    assert (recommendation.route_id, recommendation.runner_up_route_id) == ("B", "A")
    assert (recommendation.fastest_route_id, recommendation.extra_travel_time_s) == ("A", 300)


def test_the_fastest_route_on_a_tie_is_the_first_in_provider_order() -> None:
    routes = [score("A", high=5.0, time_s=3_000), score("B", time_s=3_000), score("C")]

    recommendation = rank_routes(routes).recommendation

    assert (recommendation.fastest_route_id, recommendation.extra_travel_time_s) == ("A", 0)


@pytest.mark.parametrize(
    ("no_travel", "unknown", "status"),
    [
        (0.0, 0.0, RecommendationStatus.RECOMMENDED),
        (0.0, 12.5, RecommendationStatus.PROVISIONAL),
        (3.0, 0.0, RecommendationStatus.NO_CLEAR_ROUTE),
        (3.0, 12.5, RecommendationStatus.NO_CLEAR_ROUTE),
    ],
    ids=["recommended", "provisional", "no-clear-route", "no-travel-beats-unknown"],
)
def test_status_of_the_best_route(no_travel: float, unknown: float, status: str) -> None:
    routes = [score("A", no_travel=no_travel, unknown=unknown)]

    assert rank_routes(routes).recommendation.status == status
    assert recommendation_status(routes[0].miles_by_level) == status


def test_unknown_miles_on_a_losing_route_leave_the_verdict_recommended() -> None:
    routes = [score("A", time_s=3_000), score("B", unknown=35.6, time_s=3_600)]

    recommendation = rank_routes(routes).recommendation

    assert recommendation.route_id == "A"
    assert recommendation.status is RecommendationStatus.RECOMMENDED


def test_ranking_needs_a_route() -> None:
    with pytest.raises(ValueError, match="at least one route"):
        rank_routes([])


def test_every_criterion_has_a_value() -> None:
    assert set(criterion_values(score("A"), position=1)) == set(DecidedBy)


def random_score(rng: random.Random, route_id: str) -> RouteScore:
    def miles() -> float:
        return rng.choice([0.0, 0.0, round(rng.uniform(0, 30), 1)])

    average = rng.choice([None, round(rng.uniform(0, 4), 2), 1.0])
    return score(
        route_id,
        no_travel=rng.choice([0.0, 0.0, 0.0, miles()]),
        severe=miles(),
        high=miles(),
        average=average,
        time_s=rng.choice([3_600, 3_900, rng.randint(3_000, 5_000)]),
    )


def test_the_deciding_criterion_never_disagrees_with_the_order() -> None:
    rng = random.Random(2026)
    for _ in range(500):
        routes = [random_score(rng, route_id) for route_id in "ABC"[: rng.randint(2, 3)]]

        ranking = rank_routes(routes)

        by_rank = sorted(range(len(routes)), key=lambda i: ranking.ranks[i])
        best = criterion_values(routes[by_rank[0]], position=by_rank[0] + 1)
        second = criterion_values(routes[by_rank[1]], position=by_rank[1] + 1)
        decided_by = ranking.recommendation.decided_by
        assert decided_by is not None
        earlier = list(DecidedBy)[: list(DecidedBy).index(decided_by)]
        assert all(best[c] == second[c] for c in earlier)
        winner, runner = best[decided_by], second[decided_by]
        assert winner is not None
        assert runner is None or winner < runner
