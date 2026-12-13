"""plan_routes: routes from the router, forecasts for every checkpoint and heat cell, ranked."""

import logging
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta

from django.conf import settings

from apps.routing import wiring
from apps.routing.domain.assessment import Assessment, NoForecastReason, assess
from apps.routing.domain.checkpoints import (
    CheckpointSite,
    forecast_step,
    plan_checkpoints,
    span_boundaries,
)
from apps.routing.domain.corridor import Corridor, build_heatmap, corridor_cells
from apps.routing.domain.geometry import LatLon, RouteLine, route_geometry
from apps.routing.domain.plan import (
    Checkpoint,
    CheckpointInterval,
    RouteOption,
    RoutePlan,
    TruckHour,
)
from apps.routing.domain.ranking import RouteScore, rank_routes, summarize_risk
from apps.routing.domain.risk import WeatherSample
from apps.routing.domain.timeline import slider_steps, truck_positions
from apps.routing.exceptions import TripTooLongError
from apps.routing.providers.base import RoutingProvider, TownIndex, WeatherProvider
from apps.routing.providers.geonames_towns import GEONAMES_ATTRIBUTION
from apps.routing.providers.open_meteo import OPEN_METEO_ATTRIBUTION
from apps.routing.providers.tomtom import TOMTOM_ATTRIBUTION
from apps.routing.services.deadline import Deadline
from apps.routing.services.routes import find_route_lines
from apps.routing.services.towns import NearbyTowns, route_names
from apps.routing.services.weather import (
    Gap,
    PlanForecasts,
    fetch_forecasts,
    forecast_window,
    snap,
)

logger = logging.getLogger(__name__)

# Checkpoints on all routes plus heat cells, once snapped; more is refused before any weather call.
MAX_WEATHER_PLACES = 550
ROUTE_IDS = "ABC"
CHECKPOINT_GAPS: Mapping[Gap, NoForecastReason] = {
    Gap.BEYOND_WINDOW: NoForecastReason.BEYOND_HORIZON,
    Gap.NO_FORECAST: NoForecastReason.UNAVAILABLE,
    Gap.NO_VALUE: NoForecastReason.UNAVAILABLE,
}
HOUR_GAPS: Mapping[Gap, NoForecastReason] = {
    Gap.BEYOND_WINDOW: NoForecastReason.NOT_PUBLISHED,
    Gap.NO_FORECAST: NoForecastReason.UNAVAILABLE,
    Gap.NO_VALUE: NoForecastReason.NOT_PUBLISHED,
}


def plan_routes(
    *,
    origin: LatLon,
    destination: LatLon,
    departure: datetime,
    load_lb: int,
    interval_mi: CheckpointInterval,
    routing: RoutingProvider | None = None,
    weather: WeatherProvider | None = None,
    towns: TownIndex | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> RoutePlan:
    """Up to three routes scored on the forecast at each checkpoint's ETA, for this load."""
    if departure.utcoffset() is None:
        raise ValueError("departure must be timezone-aware")
    # Hour arithmetic in UTC, so a slider hour is 3,600 seconds across a clock change.
    departure = departure.astimezone(UTC)
    started = time.perf_counter()
    deadline = Deadline.after(settings.ROUTE_PLAN_BUDGET_S, clock=clock)
    routing = routing if routing is not None else wiring.routing_provider()
    weather = weather if weather is not None else wiring.weather_provider()
    towns = towns if towns is not None else wiring.town_index()

    routed = find_route_lines(
        routing=routing,
        origin=origin,
        destination=destination,
        departure=departure,
        load_lb=load_lb,
        deadline=deadline,
    )
    lines = routed.lines
    sites = [
        plan_checkpoints(line, interval_miles=float(interval_mi), departure=departure)
        for line in lines
    ]
    corridor = corridor_cells(lines)
    places = weather_places(sites, corridor)
    if len(places) > MAX_WEATHER_PLACES:
        logger.info("plan refused: trip_too_long places=%d routes=%d", len(places), len(lines))
        raise TripTooLongError(f"{len(places)} weather places")
    last_arrival = departure + timedelta(seconds=max(line.travel_time_s for line in lines))
    window = forecast_window(
        departure=departure, last_arrival=last_arrival, horizon=weather.last_forecast_hour()
    )
    prepared_at = time.perf_counter()

    fetched = fetch_forecasts(provider=weather, places=places, window=window, deadline=deadline)
    fetched_at = time.perf_counter()

    plan = _assemble(
        lines,
        sites,
        corridor,
        fetched.forecasts,
        departure=departure,
        load_lb=load_lb,
        interval_mi=interval_mi,
        towns=NearbyTowns(towns),
        names=route_names(lines, towns),
    )
    finished_at = time.perf_counter()
    logger.info(
        "plan routes=%d routing_calls=%d checkpoints=%d cells=%d places=%d "
        "routing_ms=%.0f weather_ms=%.0f hits=%d misses=%d batches=%d failed_batches=%d "
        "compute_ms=%.0f total_ms=%.0f",
        len(lines),
        routed.calls,
        sum(len(route_sites) for route_sites in sites),
        len(corridor.cells),
        len(places),
        routed.provider_s * 1000,
        (fetched_at - prepared_at) * 1000,
        fetched.hits,
        fetched.misses,
        fetched.batches,
        fetched.failed_batches,
        (finished_at - started - routed.provider_s - (fetched_at - prepared_at)) * 1000,
        (finished_at - started) * 1000,
    )
    return plan


def weather_places(sites: Sequence[Sequence[CheckpointSite]], corridor: Corridor) -> list[LatLon]:
    """Every checkpoint and heat cell, snapped, each place once, in first-seen order."""
    seen: dict[LatLon, None] = {}
    for route_sites in sites:
        for site in route_sites:
            seen.setdefault(snap(site.point))
    for cell in corridor.cells:
        seen.setdefault(snap(LatLon(cell.lat, cell.lon)))
    return list(seen)


@dataclass(frozen=True, slots=True)
class _Scored:
    option: RouteOption
    score: RouteScore


def _assemble(
    lines: Sequence[RouteLine],
    sites: Sequence[Sequence[CheckpointSite]],
    corridor: Corridor,
    forecasts: PlanForecasts,
    *,
    departure: datetime,
    load_lb: int,
    interval_mi: CheckpointInterval,
    towns: NearbyTowns,
    names: Sequence[str | None],
) -> RoutePlan:
    steps = slider_steps(departure)
    scored = [
        _route(
            ROUTE_IDS[i],
            line,
            route_sites,
            name=names[i],
            departure=departure,
            steps=steps,
            load_lb=load_lb,
            forecasts=forecasts,
            towns=towns,
        )
        for i, (line, route_sites) in enumerate(zip(lines, sites, strict=True))
    ]
    ranking = rank_routes([route.score for route in scored])
    samples = [
        [
            _sample_or_none(forecasts.sample(snap(LatLon(cell.lat, cell.lon)), step))
            for step in steps
        ]
        for cell in corridor.cells
    ]
    shows_towns = towns.named_any or any(name is not None for name in names)
    return RoutePlan(
        departure_time=departure,
        load_weight_lb=load_lb,
        checkpoint_interval_miles=interval_mi,
        recommendation=ranking.recommendation,
        routes=tuple(
            replace(route.option, rank=rank)
            for route, rank in zip(scored, ranking.ranks, strict=True)
        ),
        heatmap=build_heatmap(corridor, samples=samples, load_lb=load_lb),
        attributions=(
            TOMTOM_ATTRIBUTION,
            OPEN_METEO_ATTRIBUTION,
            *((GEONAMES_ATTRIBUTION,) if shows_towns else ()),
        ),
    )


def _route(
    route_id: str,
    line: RouteLine,
    sites: Sequence[CheckpointSite],
    *,
    name: str | None,
    departure: datetime,
    steps: Sequence[datetime],
    load_lb: int,
    forecasts: PlanForecasts,
    towns: NearbyTowns,
) -> _Scored:
    geometry = route_geometry(line, span_boundaries=span_boundaries(sites))
    places = [snap(site.point) for site in sites]
    checkpoints: list[Checkpoint] = []
    for site, place, (start, end) in zip(sites, places, geometry.spans, strict=True):
        found = forecasts.sample(place, forecast_step(site.eta))
        assessment = _assess(found, load_lb=load_lb, gaps=CHECKPOINT_GAPS)
        checkpoints.append(
            Checkpoint(
                mile=site.mile,
                lat=site.point.lat,
                lon=site.point.lon,
                eta=site.eta,
                place=towns.near(site.point),
                span_start_mile=site.span_start_mile,
                span_end_mile=site.span_end_mile,
                geometry_start=start,
                geometry_end=end,
                weather=assessment.weather,
                risk_level=assessment.risk_level,
                reason=assessment.reason,
            )
        )
    hourly: list[TruckHour] = []
    for position in truck_positions(line, checkpoints=sites):
        found = forecasts.sample(places[position.checkpoint_index], steps[position.hour])
        assessment = _assess(found, load_lb=load_lb, gaps=HOUR_GAPS)
        hourly.append(
            TruckHour(
                mile=position.mile,
                lat=position.point.lat,
                lon=position.point.lon,
                arrived=position.arrived,
                place=towns.near(position.point),
                checkpoint_index=position.checkpoint_index,
                weather=assessment.weather,
                risk_level=assessment.risk_level,
                reason=assessment.reason,
            )
        )
    summary = summarize_risk(
        (cp.span_end_mile - cp.span_start_mile, cp.risk_level) for cp in checkpoints
    )
    option = RouteOption(
        id=route_id,
        # Known only after ranking.
        rank=0,
        name=name,
        distance_miles=line.length_miles,
        travel_time_s=line.travel_time_s,
        arrival_time=departure + timedelta(seconds=line.travel_time_s),
        geometry=geometry.coordinates,
        miles_by_level=summary.miles_by_level,
        average_risk=summary.average_risk,
        checkpoints=tuple(checkpoints),
        hourly=tuple(hourly),
    )
    score = RouteScore(route_id, summary.miles_by_level, summary.average_risk, line.travel_time_s)
    return _Scored(option, score)


def _assess(
    found: WeatherSample | Gap, *, load_lb: int, gaps: Mapping[Gap, NoForecastReason]
) -> Assessment:
    if isinstance(found, Gap):
        return assess(None, load_lb=load_lb, missing_reason=gaps[found])
    return assess(found, load_lb=load_lb, missing_reason=NoForecastReason.UNAVAILABLE)


def _sample_or_none(found: WeatherSample | Gap) -> WeatherSample | None:
    return None if isinstance(found, Gap) else found
