import threading
import time
from collections.abc import Iterator, Sequence

import pytest
from pytest_django import Settings

from apps.routing.domain.alternatives import via_points
from apps.routing.domain.geometry import LatLon, measure_route
from apps.routing.exceptions import (
    NoRouteFoundError,
    ProviderBadResponseError,
    ProviderUnavailableError,
)
from apps.routing.providers.base import ProviderRoute
from apps.routing.services.routes import TRUCK_TARE_LB, WEATHER_RESERVE_S
from apps.routing.tests.fakes import (
    CHICAGO,
    TEN_DAYS_OUT,
    Detour,
    FakeClock,
    FakeRouting,
    Fakes,
    FakeWeather,
    chicago_routes,
    plan_with,
    road_route,
)
from apps.routing.tests.plan_invariants import check_plan_invariants


def fakes_with(routing: FakeRouting) -> Fakes:
    return Fakes(routing=routing, weather=FakeWeather(last_hour=TEN_DAYS_OUT))


def via_points_of_first() -> tuple[LatLon, LatLon]:
    route = chicago_routes(1)[0]
    return via_points(measure_route(route.points, route.point_times_s))


def first_route_vias() -> set[LatLon]:
    return set(via_points_of_first())


def test_one_route_is_topped_up_through_points_either_side() -> None:
    routing = FakeRouting(chicago_routes(1))

    plan = plan_with(fakes_with(routing), load_lb=30_000)

    assert check_plan_invariants(plan) == []
    assert [route.id for route in plan.routes] == ["A", "B", "C"]
    detours = routing.detour_calls
    assert {call.via for call in detours} == first_route_vias()
    assert {(call.alternatives, call.gross_weight_lb) for call in detours} == {
        (0, TRUCK_TARE_LB + 30_000)
    }
    assert len(routing.calls) == 3


def test_kept_detours_follow_the_providers_routes_left_first() -> None:
    left, _right = via_points_of_first()
    # A slow left detour and a quick right one tell the two apart in the result.
    speeds = {left: 48.0}

    def detour(origin: LatLon, via: LatLon, destination: LatLon) -> list[ProviderRoute]:
        return [road_route([origin, via, destination], mph=speeds.get(via, 70.0), seed=3)]

    plan = plan_with(fakes_with(FakeRouting(chicago_routes(1), detour=detour)))

    assert [route.id for route in plan.routes] == ["A", "B", "C"]
    assert plan.routes[1].travel_time_s > plan.routes[2].travel_time_s


def test_two_routes_are_topped_up_to_three() -> None:
    routing = FakeRouting(chicago_routes(2))

    plan = plan_with(fakes_with(routing))

    assert check_plan_invariants(plan) == []
    assert len(plan.routes) == 3
    assert len(routing.detour_calls) == 2


def test_three_routes_need_no_detour() -> None:
    routing = FakeRouting(chicago_routes(3))

    plan_with(fakes_with(routing))

    assert routing.detour_calls == []


def copy_of_first(origin: LatLon, via: LatLon, destination: LatLon) -> list[ProviderRoute]:
    return [chicago_routes(1)[0]]


def crawling(origin: LatLon, via: LatLon, destination: LatLon) -> list[ProviderRoute]:
    return [road_route([origin, via, destination], mph=25.0, seed=5)]


@pytest.mark.parametrize(
    "detour", [copy_of_first, crawling], ids=["overlaps-the-first-route", "too-slow"]
)
def test_detours_that_fail_the_filter_are_dropped(detour: Detour) -> None:
    routing = FakeRouting(chicago_routes(1), detour=detour)

    plan = plan_with(fakes_with(routing))

    assert len(plan.routes) == 1
    assert len(routing.detour_calls) == 2


@pytest.mark.parametrize(
    "error",
    [
        NoRouteFoundError("none"),
        ProviderUnavailableError("down"),
        ProviderBadResponseError("garbled"),
    ],
    ids=lambda error: type(error).__name__,
)
def test_a_failed_detour_leaves_the_routes_that_exist(error: Exception) -> None:
    routing = FakeRouting(chicago_routes(2), detour_error=error)

    plan = plan_with(fakes_with(routing))

    assert check_plan_invariants(plan) == []
    assert [route.id for route in plan.routes] == ["A", "B"]


def test_an_unexpected_detour_error_is_not_swallowed() -> None:
    routing = FakeRouting(chicago_routes(1), detour_error=KeyError("bug"))

    with pytest.raises(KeyError, match="bug"):
        plan_with(fakes_with(routing))


@pytest.mark.parametrize(
    ("first_call_s", "detours"),
    [(2.0, 2), (20 - WEATHER_RESERVE_S - 2.0, 0), (16.0, 0)],
    ids=["plenty-left", "less-left-than-the-first-call-took", "inside-the-weather-reserve"],
)
def test_detours_are_skipped_when_the_budget_cannot_fit_them(
    first_call_s: float, detours: int, settings: Settings
) -> None:
    settings.ROUTE_PLAN_BUDGET_S = 20.0
    clock = FakeClock()
    routing = FakeRouting(chicago_routes(1), clock=clock, seconds_per_call=first_call_s)

    plan = plan_with(fakes_with(routing), clock=clock)

    assert len(routing.detour_calls) == detours
    assert len(plan.routes) == 1 + detours


@pytest.fixture
def gate() -> Iterator[threading.Event]:
    event = threading.Event()
    yield event
    event.set()


def test_a_detour_still_running_at_its_window_is_dropped_without_waiting(
    gate: threading.Event, settings: Settings
) -> None:
    settings.ROUTE_PLAN_BUDGET_S = WEATHER_RESERVE_S + 0.3

    def stuck(origin: LatLon, via: LatLon, destination: LatLon) -> Sequence[ProviderRoute]:
        gate.wait(timeout=10)
        return chicago_routes(3)[1:2]

    routing = FakeRouting(chicago_routes(1), detour=stuck)
    started = time.monotonic()

    plan = plan_with(fakes_with(routing))

    assert time.monotonic() - started < 2.0
    assert len(plan.routes) == 1
    assert not gate.is_set()


def degenerate() -> ProviderRoute:
    return ProviderRoute(
        points=(CHICAGO, CHICAGO), point_times_s=(0.0, 60.0), distance_miles=0.0, travel_time_s=60.0
    )


def test_a_route_with_no_length_is_dropped() -> None:
    routing = FakeRouting((degenerate(), chicago_routes(1)[0]), detour=None)

    plan = plan_with(fakes_with(routing))

    assert len(plan.routes) == 1
    assert plan.routes[0].distance_miles > 200


def test_only_unusable_routes_is_a_bad_provider_response() -> None:
    routing = FakeRouting((degenerate(),))

    with pytest.raises(ProviderBadResponseError, match="no usable route"):
        plan_with(fakes_with(routing))
