"""Fake providers behind the Protocols, for service, endpoint and fixture tests; no network."""

import functools
import math
import random
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from itertools import pairwise

import pytest

from apps.routing import wiring
from apps.routing.domain.geometry import (
    METRES_PER_MILE,
    LatLon,
    destination_point,
    haversine_miles,
    initial_bearing_deg,
)
from apps.routing.domain.places import PlaceSuggestion
from apps.routing.domain.plan import CheckpointInterval, RoutePlan
from apps.routing.domain.risk import WeatherSample
from apps.routing.exceptions import NoRouteFoundError, ProviderUnavailableError
from apps.routing.providers.base import HourlyForecast, ProviderRoute, Town
from apps.routing.providers.geonames_towns import GeoNamesTownIndex
from apps.routing.services import plan_routes
from apps.routing.tests.domain.synthetic import JITTER_M, WIGGLES, SyntheticRoute

HOUR = timedelta(hours=1)
# Bends fade in over the first and last mile, so a route starts and ends on its waypoints.
TAPER_MILES = 1.0
# A held weather batch gives up after this long, so a test can never hang on it.
HOLD_LIMIT_S = 10.0
# Open-Meteo reports mph to 1 decimal and inches to about 3.
SPEED_DECIMALS = 1
RATE_DECIMALS = 3

type Conditions = Callable[[LatLon, datetime], WeatherSample | None]
type BatchRule = Callable[[tuple[LatLon, ...]], bool]
type Detour = Callable[[LatLon, LatLon, LatLon], Sequence[ProviderRoute]]

CALM = WeatherSample(wind_mph=8.0, gust_mph=14.0, rain_in_hr=0.0, snow_in_hr=0.0)


def calm(place: LatLon, step: datetime) -> WeatherSample | None:
    return CALM


@dataclass(frozen=True, slots=True)
class Zone:
    centre: LatLon
    radius_miles: float
    sample: WeatherSample | None


def zones(*areas: Zone, default: WeatherSample | None = CALM) -> Conditions:
    """Weather by place, the same every hour: the first zone holding the place, else default."""

    def conditions(place: LatLon, step: datetime) -> WeatherSample | None:
        for zone in areas:
            if haversine_miles(place, zone.centre) <= zone.radius_miles:
                return zone.sample
        return default

    return conditions


# Routes


def road_route(
    waypoints: Sequence[LatLon],
    *,
    mph: float = 60.0,
    spacing_miles: float = 0.07,
    seed: int = 0,
) -> ProviderRoute:
    """A road-like route through the waypoints: 100-300 m bends, varying speed, whole seconds."""
    if len(waypoints) < 2:
        raise ValueError("a road needs two or more waypoints")
    rng = random.Random(seed)
    phases = [rng.uniform(0, 2 * math.pi) for _ in range(len(WIGGLES) + 1)]
    total = sum(haversine_miles(a, b) for a, b in pairwise(waypoints))
    points: list[LatLon] = []
    walked = 0.0
    for a, b in pairwise(waypoints):
        leg = haversine_miles(a, b)
        heading = initial_bearing_deg(a, b)
        steps = max(1, math.ceil(leg / spacing_miles))
        for k in range(steps):
            along = walked + leg * k / steps
            taper = min(1.0, along / TAPER_MILES, (total - along) / TAPER_MILES)
            along_m = along * METRES_PER_MILE
            offset_m = taper * (
                sum(
                    amplitude * math.sin(2 * math.pi * along_m / wavelength + phase)
                    for (amplitude, wavelength), phase in zip(WIGGLES, phases, strict=False)
                )
                + rng.gauss(0, JITTER_M)
            )
            base = destination_point(a, bearing_deg=heading, miles=leg * k / steps)
            points.append(
                destination_point(base, bearing_deg=heading + 90, miles=offset_m / METRES_PER_MILE)
            )
        walked += leg
    points.append(waypoints[-1])
    return _timed(points, mph=mph, phase=phases[-1])


def _timed(points: Sequence[LatLon], *, mph: float, phase: float) -> ProviderRoute:
    # Speed drifts 8 mph either side of mph; times are whole seconds, as the router reports them.
    times = [0.0]
    elapsed = walked = 0.0
    for a, b in pairwise(points):
        segment = haversine_miles(a, b)
        walked += segment
        elapsed += segment / (mph + 8 * math.sin(2 * math.pi * walked / 90 + phase)) * 3600
        times.append(float(round(elapsed)))
    return ProviderRoute(
        points=tuple(points),
        point_times_s=tuple(times),
        distance_miles=walked,
        travel_time_s=times[-1],
    )


def waypoint_route(waypoints: Sequence[LatLon], *, travel_time_s: float) -> ProviderRoute:
    """Straight between the waypoints at one steady speed: compact lines for fixtures."""
    miles = [0.0]
    for a, b in pairwise(waypoints):
        miles.append(miles[-1] + haversine_miles(a, b))
    times = tuple(travel_time_s * mile / miles[-1] for mile in miles)
    return ProviderRoute(tuple(waypoints), times, miles[-1], travel_time_s)


def provider_route(route: SyntheticRoute) -> ProviderRoute:
    """A synthetic road (tests.domain.synthetic) as the router would return it."""
    distance = sum(haversine_miles(a, b) for a, b in pairwise(route.points))
    return ProviderRoute(route.points, route.times_s, distance, route.times_s[-1])


def alternative_vias(
    origin: LatLon, destination: LatLon, *, count: int = 3, spread_miles: float = 40.0
) -> tuple[LatLon, ...]:
    """Midpoints for count routes: the first on the direct line, the rest to alternate sides."""
    middle = LatLon((origin.lat + destination.lat) / 2, (origin.lon + destination.lon) / 2)
    side = initial_bearing_deg(origin, destination) + 90
    return tuple(
        destination_point(
            middle, bearing_deg=side, miles=spread_miles * math.ceil(i / 2) * (1 if i % 2 else -1)
        )
        for i in range(count)
    )


def alternative_routes(
    origin: LatLon,
    destination: LatLon,
    *,
    count: int = 3,
    spread_miles: float = 40.0,
    mph: Sequence[float] = (62.0, 60.0, 58.0),
    spacing_miles: float = 0.07,
    seed: int = 0,
) -> tuple[ProviderRoute, ...]:
    """count road-like routes through alternative_vias, in that order."""
    vias = alternative_vias(origin, destination, count=count, spread_miles=spread_miles)
    return tuple(
        road_route(
            [origin, via, destination],
            mph=mph[i % len(mph)],
            spacing_miles=spacing_miles,
            seed=seed + i,
        )
        for i, via in enumerate(vias)
    )


def road_detour(origin: LatLon, via: LatLon, destination: LatLon) -> tuple[ProviderRoute, ...]:
    return (road_route([origin, via, destination], mph=57.0, seed=99),)


@dataclass(frozen=True, slots=True)
class RoutingCall:
    origin: LatLon
    destination: LatLon
    departure: datetime
    gross_weight_lb: int
    alternatives: int
    via: LatLon | None


class FakeClock:
    """A monotonic clock that moves only when told to."""

    def __init__(self, start: float = 1_000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeRouting:
    """Returns the given routes (at most alternatives + 1); a via call goes through detour."""

    def __init__(
        self,
        routes: Sequence[ProviderRoute],
        *,
        detour: Detour | None = road_detour,
        error: Exception | None = None,
        detour_error: Exception | None = None,
        clock: FakeClock | None = None,
        seconds_per_call: float = 0.0,
    ) -> None:
        self._routes = tuple(routes)
        self._detour = detour
        self._error = error
        self._detour_error = detour_error
        self._clock = clock
        self._seconds_per_call = seconds_per_call
        self._lock = threading.Lock()
        self.calls: list[RoutingCall] = []

    def find_routes(
        self,
        *,
        origin: LatLon,
        destination: LatLon,
        departure: datetime,
        gross_weight_lb: int,
        alternatives: int,
        via: LatLon | None = None,
    ) -> tuple[ProviderRoute, ...]:
        with self._lock:
            self.calls.append(
                RoutingCall(origin, destination, departure, gross_weight_lb, alternatives, via)
            )
            if self._clock is not None:
                self._clock.advance(self._seconds_per_call)
        if via is None:
            if self._error is not None:
                raise self._error
            return self._routes[: alternatives + 1]
        if self._detour_error is not None:
            raise self._detour_error
        if self._detour is None:
            raise NoRouteFoundError("fake router has no detour")
        return tuple(self._detour(origin, via, destination))

    @property
    def detour_calls(self) -> list[RoutingCall]:
        return [call for call in self.calls if call.via is not None]


# Weather


@dataclass(frozen=True, slots=True)
class WeatherCall:
    places: tuple[LatLon, ...]
    start: datetime
    hours: int


def _unavailable() -> Exception:
    return ProviderUnavailableError("fake weather batch failed")


class FakeWeather:
    """Hourly forecasts from conditions(place, step) up to last_hour; batches can fail or hang."""

    def __init__(
        self,
        conditions: Conditions = calm,
        *,
        last_hour: datetime,
        max_places_per_request: int = 100,
        fail_batch: BatchRule | None = None,
        failure: Callable[[], Exception] = _unavailable,
        unusable: Callable[[LatLon], bool] | None = None,
        hold_batch: BatchRule | None = None,
        delay_s: float = 0.0,
    ) -> None:
        self._conditions = conditions
        self._last_hour = last_hour
        self.max_places_per_request = max_places_per_request
        self._fail_batch = fail_batch
        self._failure = failure
        self._unusable = unusable
        self._hold_batch = hold_batch
        self._delay_s = delay_s
        self._lock = threading.Lock()
        self._in_flight = 0
        self.max_in_flight = 0
        self.calls: list[WeatherCall] = []
        self.failed: list[WeatherCall] = []
        # Held batches wait for this; set it when the test is done with them.
        self.release = threading.Event()

    def last_forecast_hour(self) -> datetime:
        return self._last_hour

    def hourly(
        self, *, places: Sequence[LatLon], start: datetime, hours: int
    ) -> tuple[HourlyForecast | None, ...]:
        batch = tuple(places)
        if not 1 <= len(batch) <= self.max_places_per_request:
            raise ValueError("between 1 and max_places_per_request places per call")
        with self._lock:
            self.calls.append(WeatherCall(batch, start, hours))
            self._in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self._in_flight)
        try:
            if self._delay_s:
                time.sleep(self._delay_s)
            if self._hold_batch is not None and self._hold_batch(batch):
                self.release.wait(timeout=HOLD_LIMIT_S)
            if self._fail_batch is not None and self._fail_batch(batch):
                with self._lock:
                    self.failed.append(WeatherCall(batch, start, hours))
                raise self._failure()
            return tuple(
                None
                if self._unusable is not None and self._unusable(place)
                else self._forecast(place, start, hours)
                for place in batch
            )
        finally:
            with self._lock:
                self._in_flight -= 1

    def _forecast(self, place: LatLon, start: datetime, hours: int) -> HourlyForecast:
        samples = [
            self._conditions(place, step) if step <= self._last_hour else None
            for step in (start + h * HOUR for h in range(hours))
        ]
        return HourlyForecast(
            start=start,
            wind_mph=_series(samples, lambda s: s.wind_mph, SPEED_DECIMALS),
            gust_mph=_series(samples, lambda s: s.gust_mph, SPEED_DECIMALS),
            rain_in_hr=_series(samples, lambda s: s.rain_in_hr, RATE_DECIMALS),
            snow_in_hr=_series(samples, lambda s: s.snow_in_hr, RATE_DECIMALS),
        )

    @property
    def places_asked(self) -> list[LatLon]:
        return [place for call in self.calls for place in call.places]

    def wait_idle(self, timeout_s: float = HOLD_LIMIT_S) -> bool:
        """True once no batch is running, for tests that let a held batch finish late."""
        give_up = time.monotonic() + timeout_s
        while time.monotonic() < give_up:
            with self._lock:
                if self._in_flight == 0:
                    return True
            time.sleep(0.005)
        return False


def _series(
    samples: Sequence[WeatherSample | None],
    value: Callable[[WeatherSample], float | None],
    decimals: int,
) -> tuple[float | None, ...]:
    picked = (None if sample is None else value(sample) for sample in samples)
    return tuple(None if v is None else round(v, decimals) for v in picked)


# Search and towns


class FakePlaceSearch:
    def __init__(
        self, suggestions: Sequence[PlaceSuggestion] = (), *, error: Exception | None = None
    ) -> None:
        self._suggestions = tuple(suggestions)
        self._error = error
        self.calls: list[tuple[str, int]] = []

    def search(self, *, text: str, limit: int) -> tuple[PlaceSuggestion, ...]:
        self.calls.append((text, limit))
        if self._error is not None:
            raise self._error
        return self._suggestions[:limit]


def town_index(towns: Sequence[Town] = ()) -> GeoNamesTownIndex:
    """The real grid index over a handful of towns."""
    return GeoNamesTownIndex(towns)


def town(name: str, region: str, lat: float, lon: float, population: int = 50_000) -> Town:
    return Town(name, region, LatLon(lat, lon), population)


# Scenarios


@dataclass
class Fakes:
    """One fake per Protocol; install() makes the views use them."""

    routing: FakeRouting
    weather: FakeWeather
    towns: GeoNamesTownIndex = field(default_factory=town_index)
    search: FakePlaceSearch = field(default_factory=FakePlaceSearch)

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(wiring, "routing_provider", lambda: self.routing)
        monkeypatch.setattr(wiring, "weather_provider", lambda: self.weather)
        monkeypatch.setattr(wiring, "town_index", lambda: self.towns)
        monkeypatch.setattr(wiring, "place_search_provider", lambda: self.search)


CHICAGO = LatLon(41.87811, -87.6298)
ST_LOUIS = LatLon(38.627, -90.1994)
DEPARTURE = datetime(2026, 12, 14, 12, 20, tzinfo=UTC)
TEN_DAYS_OUT = DEPARTURE + timedelta(days=10)


@functools.cache
def chicago_routes(count: int = 3) -> tuple[ProviderRoute, ...]:
    """Built once per process; routes are immutable."""
    return alternative_routes(CHICAGO, ST_LOUIS, count=count)


def chicago_fakes(
    weather: FakeWeather | None = None,
    *,
    count: int = 3,
    towns: Sequence[Town] = (),
    detour: Detour | None = road_detour,
) -> Fakes:
    """count routes from Chicago to St. Louis (about 270 miles); calm weather by default."""
    return Fakes(
        routing=FakeRouting(chicago_routes(count), detour=detour),
        weather=weather if weather is not None else FakeWeather(last_hour=TEN_DAYS_OUT),
        towns=town_index(towns),
    )


def plan_with(
    fakes: Fakes,
    *,
    origin: LatLon = CHICAGO,
    destination: LatLon = ST_LOUIS,
    departure: datetime = DEPARTURE,
    load_lb: int = 42_000,
    interval: CheckpointInterval = CheckpointInterval.MILES_25,
    clock: Callable[[], float] = time.monotonic,
) -> RoutePlan:
    return plan_routes(
        origin=origin,
        destination=destination,
        departure=departure,
        load_lb=load_lb,
        interval_mi=interval,
        routing=fakes.routing,
        weather=fakes.weather,
        towns=fakes.towns,
        clock=clock,
    )


def steady_route(points: Sequence[LatLon], *, mph: float = 60.0) -> ProviderRoute:
    """The router's reply for a route through the points at one speed."""
    times = [0.0]
    for a, b in pairwise(points):
        times.append(times[-1] + haversine_miles(a, b) / mph * 3600)
    return provider_route(SyntheticRoute(tuple(points), tuple(times)))


def plan_over(
    routes: Sequence[ProviderRoute],
    weather: FakeWeather,
    *,
    departure: datetime = DEPARTURE,
    load_lb: int = 42_000,
    interval: CheckpointInterval = CheckpointInterval.MILES_25,
) -> RoutePlan:
    """plan_routes over exactly these routes, with no detours."""
    fakes = Fakes(routing=FakeRouting(routes, detour=None), weather=weather)
    return plan_with(fakes, departure=departure, load_lb=load_lb, interval=interval)
