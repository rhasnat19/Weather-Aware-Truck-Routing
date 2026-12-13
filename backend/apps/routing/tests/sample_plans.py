"""The five frontend fixture plans: only inputs are chosen here, plan_routes makes the rest."""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from itertools import pairwise

from apps.routing.domain.checkpoints import forecast_step
from apps.routing.domain.geometry import (
    LatLon,
    even_marks,
    haversine_miles,
    measure_route,
    points_along,
)
from apps.routing.domain.plan import CheckpointInterval, RoutePlan
from apps.routing.domain.risk import WeatherSample
from apps.routing.providers.base import ProviderRoute, Town
from apps.routing.services import plan_routes
from apps.routing.services.weather import cache as forecast_cache
from apps.routing.tests.fakes import FakeRouting, FakeWeather, town_index, waypoint_route

DEPARTURE = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
INTERVAL = CheckpointInterval.MILES_25
# Far past every trip here; only the provisional plan runs out of forecast.
FULL_FORECAST = timedelta(days=10)
# Every 12 hours after departure the weather eases a step, so the slider has something to show.
EASE_EVERY = timedelta(hours=12)
# A place takes the weather of the nearest of these marks along any route.
MARK_EVERY_MILES = 1.0
# Routes this much farther away than the nearest still count as running through the place.
SHARED_WITHIN_MILES = 1.0
HEAT_LATTICE_DEG = 0.25
# The sparse plan's heat cells north of here have no forecast at all.
BLANK_NORTH_OF_LAT = 41.0


# Populations are invented: they only order the towns when routes are named.
def _town(name: str, region: str, lat: float, lon: float, population: int) -> Town:
    return Town(name, region, LatLon(lat, lon), population)


CHICAGO = _town("Chicago", "IL", 41.87811, -87.62980, 2_700_000)
JOLIET = _town("Joliet", "IL", 41.52500, -88.08170, 150_000)
DWIGHT = _town("Dwight", "IL", 41.09450, -88.42560, 4_000)
PONTIAC = _town("Pontiac", "IL", 40.88090, -88.62980, 12_000)
BLOOMINGTON = _town("Bloomington", "IL", 40.48420, -88.99370, 78_000)
LINCOLN = _town("Lincoln", "IL", 40.14840, -89.36480, 14_000)
SPRINGFIELD = _town("Springfield", "IL", 39.78170, -89.65010, 115_000)
LITCHFIELD = _town("Litchfield", "IL", 39.17530, -89.65430, 7_000)
EDWARDSVILLE = _town("Edwardsville", "IL", 38.81140, -89.95320, 25_000)
KANKAKEE = _town("Kankakee", "IL", 41.12000, -87.86120, 20_000)
CHAMPAIGN = _town("Champaign", "IL", 40.11640, -88.24340, 88_000)
MATTOON = _town("Mattoon", "IL", 39.48310, -88.37280, 18_000)
EFFINGHAM = _town("Effingham", "IL", 39.12000, -88.54340, 30_000)
VANDALIA = _town("Vandalia", "IL", 38.96060, -89.09370, 7_000)
HIGHLAND = _town("Highland", "IL", 38.73950, -89.67120, 10_000)
OTTAWA = _town("Ottawa", "IL", 41.34560, -88.84260, 18_000)
PEORIA = _town("Peoria", "IL", 40.69360, -89.58900, 113_000)
CANTON = _town("Canton", "IL", 40.55810, -90.03510, 14_000)
JACKSONVILLE = _town("Jacksonville", "IL", 39.73390, -90.22900, 19_000)
ALTON = _town("Alton", "IL", 38.89060, -90.18430, 27_000)
ST_LOUIS = _town("St. Louis", "MO", 38.62700, -90.19940, 300_000)

VIA_I55 = (
    CHICAGO,
    JOLIET,
    DWIGHT,
    PONTIAC,
    BLOOMINGTON,
    LINCOLN,
    SPRINGFIELD,
    LITCHFIELD,
    EDWARDSVILLE,
    ST_LOUIS,
)
VIA_I57 = (CHICAGO, KANKAKEE, CHAMPAIGN, MATTOON, EFFINGHAM, VANDALIA, HIGHLAND, ST_LOUIS)
VIA_PEORIA = (CHICAGO, JOLIET, OTTAWA, PEORIA, CANTON, JACKSONVILLE, ALTON, ST_LOUIS)
TOWNS = tuple(dict.fromkeys((*VIA_I55, *VIA_I57, *VIA_PEORIA)))

CALM = WeatherSample(wind_mph=9.0, gust_mph=15.0, rain_in_hr=0.0, snow_in_hr=0.0)
BREEZY = WeatherSample(wind_mph=27.0, gust_mph=36.0, rain_in_hr=0.02, snow_in_hr=0.0)
SHOWERS = WeatherSample(wind_mph=14.0, gust_mph=22.0, rain_in_hr=0.18, snow_in_hr=0.0)
HEAVY_RAIN = WeatherSample(wind_mph=18.0, gust_mph=29.0, rain_in_hr=0.36, snow_in_hr=0.0)
LIGHT_SNOW = WeatherSample(wind_mph=16.0, gust_mph=24.0, rain_in_hr=0.0, snow_in_hr=0.7)
SNOW = WeatherSample(wind_mph=20.0, gust_mph=30.0, rain_in_hr=0.0, snow_in_hr=1.4)
WINDY = WeatherSample(wind_mph=38.0, gust_mph=51.0, rain_in_hr=0.05, snow_in_hr=0.0)
GALE = WeatherSample(wind_mph=48.0, gust_mph=63.0, rain_in_hr=0.12, snow_in_hr=0.0)
STORM = WeatherSample(wind_mph=57.0, gust_mph=72.0, rain_in_hr=0.62, snow_in_hr=0.0)
EASED: dict[WeatherSample, WeatherSample] = {
    STORM: GALE,
    GALE: WINDY,
    WINDY: BREEZY,
    BREEZY: CALM,
    HEAVY_RAIN: SHOWERS,
    SHOWERS: CALM,
    SNOW: LIGHT_SNOW,
    LIGHT_SNOW: CALM,
}

# (end mile, weather) in order. Each stretch ends halfway between checkpoints, so it covers
# whole checkpoint stretches and a place snapped to about 1 km never crosses an edge.
type Stretches = tuple[tuple[float, WeatherSample], ...]


@dataclass(frozen=True, slots=True)
class RouteSpec:
    towns: tuple[Town, ...]
    mph: float
    stretches: Stretches

    def weather_at(self, mile: float) -> WeatherSample:
        return next(weather for end, weather in self.stretches if mile < end)

    def provider_route(self) -> ProviderRoute:
        points = [town.position for town in self.towns]
        miles = sum(haversine_miles(a, b) for a, b in pairwise(points))
        # Whole minutes, as these samples have always had.
        return waypoint_route(points, travel_time_s=round(miles / self.mph * 60) * 60.0)


@dataclass(frozen=True, slots=True)
class Scenario:
    load_lb: int
    routes: tuple[RouteSpec, ...]
    departure: datetime = DEPARTURE
    # Slider hours with a forecast; None is the whole trip.
    forecast_hours: int | None = None
    named_places: bool = True
    gusts: bool = True
    blank_cells: bool = False


class StretchWeather:
    """A place takes the stretch of the nearest route mark, easing a step every 12 hours."""

    def __init__(self, routes: Sequence[ProviderRoute], scenario: Scenario) -> None:
        self._marks: list[list[tuple[LatLon, WeatherSample]]] = []
        for route, spec in zip(routes, scenario.routes, strict=True):
            line = measure_route(route.points, route.point_times_s)
            miles = even_marks(line.length_miles, MARK_EVERY_MILES)
            self._marks.append(
                [
                    (point, spec.weather_at(mile))
                    for mile, point in zip(miles, points_along(line, miles), strict=True)
                ]
            )
        self._departure = scenario.departure
        self._gusts = scenario.gusts
        self._nearest: dict[LatLon, WeatherSample] = {}

    def _weather_near(self, place: LatLon) -> WeatherSample:
        nearest = [
            min(
                ((haversine_miles(place, point), weather) for point, weather in marks),
                key=lambda mark: mark[0],
            )
            for marks in self._marks
        ]
        closest = min(distance for distance, _ in nearest)
        # On a stretch routes share (both ends, Chicago to Joliet) the earlier route's weather wins.
        return next(w for d, w in nearest if d <= closest + SHARED_WITHIN_MILES)

    def __call__(self, place: LatLon, step: datetime) -> WeatherSample | None:
        if place not in self._nearest:
            self._nearest[place] = self._weather_near(place)
        weather = self._nearest[place]
        for _ in range(max(0, (step - self._departure) // EASE_EVERY)):
            weather = EASED.get(weather, weather)
        return weather if self._gusts else replace(weather, gust_mph=None)


def _blank_cell(place: LatLon) -> bool:
    on_lattice = (place.lat / HEAT_LATTICE_DEG).is_integer() and (
        place.lon / HEAT_LATTICE_DEG
    ).is_integer()
    return on_lattice and place.lat > BLANK_NORTH_OF_LAT


def build_plan(scenario: Scenario) -> RoutePlan:
    routes = tuple(spec.provider_route() for spec in scenario.routes)
    last_hour = (
        scenario.departure + FULL_FORECAST
        if scenario.forecast_hours is None
        else forecast_step(scenario.departure) + timedelta(hours=scenario.forecast_hours - 1)
    )
    weather = FakeWeather(
        StretchWeather(routes, scenario),
        last_hour=last_hour,
        unusable=_blank_cell if scenario.blank_cells else None,
    )
    # Scenarios share places and days, so one scenario's forecasts must not serve another.
    forecast_cache.clear()
    return plan_routes(
        origin=CHICAGO.position,
        destination=ST_LOUIS.position,
        departure=scenario.departure,
        load_lb=scenario.load_lb,
        interval_mi=INTERVAL,
        routing=FakeRouting(routes, detour=None),
        weather=weather,
        towns=town_index(TOWNS if scenario.named_places else ()),
    )


END = math.inf

RECOMMENDED = Scenario(
    load_lb=42_000,
    routes=(
        RouteSpec(
            VIA_I55,
            61.0,
            ((62.5, CALM), (87.5, BREEZY), (137.5, WINDY), (187.5, SHOWERS), (END, CALM)),
        ),
        RouteSpec(VIA_I57, 63.0, ((62.5, CALM), (112.5, BREEZY), (162.5, HEAVY_RAIN), (END, CALM))),
        RouteSpec(
            VIA_PEORIA,
            56.0,
            (
                (37.5, CALM),
                (87.5, WINDY),
                (112.5, GALE),
                (162.5, STORM),
                (187.5, GALE),
                (237.5, WINDY),
                (END, BREEZY),
            ),
        ),
    ),
)

PROVISIONAL = Scenario(
    load_lb=25_000,
    departure=datetime(2026, 12, 20, 21, 0, tzinfo=UTC),
    forecast_hours=3,
    routes=(
        RouteSpec(VIA_I55, 61.0, ((37.5, CALM), (87.5, BREEZY), (END, CALM))),
        RouteSpec(VIA_I57, 63.0, ((37.5, CALM), (87.5, HEAVY_RAIN), (END, SHOWERS))),
        RouteSpec(VIA_PEORIA, 56.0, ((37.5, CALM), (112.5, SNOW), (END, CALM))),
    ),
)

NO_CLEAR_ROUTE = Scenario(
    load_lb=42_000,
    routes=(
        RouteSpec(VIA_I55, 61.0, ((112.5, BREEZY), (137.5, WINDY), (162.5, GALE), (END, SHOWERS))),
        RouteSpec(VIA_I57, 63.0, ((62.5, CALM), (87.5, WINDY), (137.5, STORM), (END, HEAVY_RAIN))),
        RouteSpec(VIA_PEORIA, 56.0, ((37.5, BREEZY), (112.5, STORM), (162.5, GALE), (END, WINDY))),
    ),
)

TWO_ROUTES = Scenario(
    load_lb=25_000,
    routes=(
        RouteSpec(VIA_I55, 61.0, ((62.5, CALM), (162.5, BREEZY), (END, CALM))),
        RouteSpec(VIA_I57, 63.0, ((37.5, CALM), (62.5, SHOWERS), (END, CALM))),
    ),
)

SPARSE = Scenario(
    load_lb=25_000,
    named_places=False,
    gusts=False,
    blank_cells=True,
    routes=(RouteSpec(VIA_I55, 61.0, ((87.5, CALM), (137.5, BREEZY), (END, CALM))),),
)


def plan_recommended() -> RoutePlan:
    """B wins on Severe miles over the faster A (a load-rule stretch); C crosses No Travel."""
    return build_plan(RECOMMENDED)


def plan_provisional() -> RoutePlan:
    """Only the first three hours have a forecast, so the best route's later miles are unknown."""
    return build_plan(PROVISIONAL)


def plan_no_clear_route() -> RoutePlan:
    """Every route crosses No Travel weather; A has the fewest such miles."""
    return build_plan(NO_CLEAR_ROUTE)


def plan_two_routes() -> RoutePlan:
    """Only two routes; neither has High or worse, so the lower average risk wins."""
    return build_plan(TWO_ROUTES)


def plan_sparse() -> RoutePlan:
    """One route with no town names, no gusts and some heat cells with no forecast at all."""
    return build_plan(SPARSE)


# Export name in the frontend fixture -> builder.
SAMPLE_PLANS: dict[str, Callable[[], RoutePlan]] = {
    "planRecommended": plan_recommended,
    "planProvisional": plan_provisional,
    "planNoClearRoute": plan_no_clear_route,
    "planTwoRoutes": plan_two_routes,
    "planSparse": plan_sparse,
}
