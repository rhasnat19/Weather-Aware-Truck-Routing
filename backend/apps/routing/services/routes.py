"""Up to three truck routes: the provider's alternatives, then detours to either side."""

import logging
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import datetime

from apps.routing.domain.alternatives import select_alternatives, via_points
from apps.routing.domain.geometry import LatLon, RouteLine, measure_route
from apps.routing.domain.plan import MAX_ROUTES
from apps.routing.exceptions import (
    NoRouteFoundError,
    ProviderBadResponseError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    RoutingTimeoutError,
)
from apps.routing.providers.base import ProviderRoute, RoutingProvider
from apps.routing.services.deadline import Deadline

logger = logging.getLogger(__name__)

# The router gets gross weight: an empty tractor-trailer plus the entered load.
TRUCK_TARE_LB = 35_000
PROVIDER_ALTERNATIVES = 2
# Kept back for weather when deciding whether extra routing calls still fit the budget.
WEATHER_RESERVE_S = 5.0
# One detour to each side of the first route, requested together.
DETOURS = 2
DETOUR_ERRORS = (NoRouteFoundError, ProviderUnavailableError, ProviderBadResponseError)


@dataclass(frozen=True, slots=True)
class Routed:
    lines: tuple[RouteLine, ...]
    calls: int
    # Time spent waiting on the router, apart from measuring and filtering its routes.
    provider_s: float


def find_route_lines(
    *,
    routing: RoutingProvider,
    origin: LatLon,
    destination: LatLon,
    departure: datetime,
    load_lb: int,
    deadline: Deadline,
) -> Routed:
    """Provider order, then kept detours; the first call's errors are the plan's errors."""
    gross_weight_lb = TRUCK_TARE_LB + load_lb
    started = deadline.clock()
    waited = time.perf_counter()
    routes: tuple[ProviderRoute, ...] | None
    try:
        routes = routing.find_routes(
            origin=origin,
            destination=destination,
            departure=departure,
            gross_weight_lb=gross_weight_lb,
            alternatives=PROVIDER_ALTERNATIVES,
        )
    except ProviderTimeoutError:
        routes = None
    if routes is None:
        # Raised outside the except so no context is chained.
        raise RoutingTimeoutError("routing: no answer within the call limit")
    first_call_s = deadline.clock() - started
    provider_s = time.perf_counter() - waited
    if not routes:
        raise NoRouteFoundError("routing returned no route")
    lines = _measured(routes[:MAX_ROUTES])
    if not lines:
        raise ProviderBadResponseError("routing returned no usable route")
    if len(lines) >= MAX_ROUTES:
        return Routed(tuple(lines), calls=1, provider_s=provider_s)

    # A detour call is assumed to take about as long as the first call did.
    window_s = deadline.remaining() - WEATHER_RESERVE_S
    if window_s < first_call_s or window_s <= 0:
        logger.info("routing top-up skipped: window_ms=%d", max(0.0, window_s) * 1000)
        return Routed(tuple(lines), calls=1, provider_s=provider_s)
    candidates, detour_s = _detour_lines(
        routing,
        lines[0],
        origin=origin,
        destination=destination,
        departure=departure,
        gross_weight_lb=gross_weight_lb,
        timeout_s=window_s,
    )
    kept = select_alternatives(routes=lines, candidates=candidates)
    return Routed(
        (*lines, *(candidates[i] for i in kept)),
        calls=1 + DETOURS,
        provider_s=provider_s + detour_s,
    )


def _detour_lines(
    routing: RoutingProvider,
    base: RouteLine,
    *,
    origin: LatLon,
    destination: LatLon,
    departure: datetime,
    gross_weight_lb: int,
    timeout_s: float,
) -> tuple[list[RouteLine], float]:
    """Routes through the points either side of the base route, left first, and the wait."""
    vias = via_points(base)
    waited = time.perf_counter()
    # Not a with-block: its exit would wait for a call still running past the window.
    pool = ThreadPoolExecutor(max_workers=DETOURS, thread_name_prefix="detour")
    try:
        futures = [
            pool.submit(
                routing.find_routes,
                origin=origin,
                destination=destination,
                departure=departure,
                gross_weight_lb=gross_weight_lb,
                alternatives=0,
                via=via,
            )
            for via in vias
        ]
        done, _ = wait(futures, timeout=timeout_s)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    waited_s = time.perf_counter() - waited
    lines: list[RouteLine] = []
    for future in futures:
        if future not in done:
            logger.warning("routing detour missed its window")
            continue
        error = future.exception()
        if isinstance(error, DETOUR_ERRORS):
            logger.info("routing detour skipped: code=%s", error.code)
            continue
        if error is not None:
            raise error
        lines.extend(_measured(future.result()))
    return lines, waited_s


def _measured(routes: Iterable[ProviderRoute]) -> list[RouteLine]:
    lines: list[RouteLine] = []
    for route in routes:
        try:
            lines.append(measure_route(route.points, route.point_times_s))
        except ValueError:
            logger.warning("routing: dropped a route with no length or no travel time")
    return lines
