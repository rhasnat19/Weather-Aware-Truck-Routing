"""Provider Protocols and the typed values adapters return; raw payloads never pass this line."""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from itertools import pairwise
from typing import Protocol

from apps.routing.domain.geometry import LatLon
from apps.routing.domain.places import PlaceSuggestion
from apps.routing.domain.risk import weather_sample


@dataclass(frozen=True, slots=True)
class ProviderRoute:
    """One route as the router returned it, converted to miles and seconds."""

    points: tuple[LatLon, ...]
    # Cumulative drive seconds at every point: same length as points, first 0, never decreasing.
    point_times_s: tuple[float, ...]
    distance_miles: float
    travel_time_s: float

    def __post_init__(self) -> None:
        if len(self.points) < 2 or len(self.point_times_s) != len(self.points):
            raise ValueError("a route needs two or more points, each with a time")
        if self.point_times_s[0] != 0 or any(
            later < earlier for earlier, later in pairwise(self.point_times_s)
        ):
            raise ValueError("point times must start at 0 and never decrease")
        if not all(math.isfinite(v) and v >= 0 for v in (self.distance_miles, self.travel_time_s)):
            raise ValueError("distance and travel time must be finite and not negative")


@dataclass(frozen=True, slots=True)
class HourlyForecast:
    """Hourly values from `start`; None means no usable forecast for that hour."""

    start: datetime
    wind_mph: tuple[float | None, ...]
    gust_mph: tuple[float | None, ...]
    rain_in_hr: tuple[float | None, ...]
    snow_in_hr: tuple[float | None, ...]

    def __post_init__(self) -> None:
        if self.start.utcoffset() != timedelta(0) or self.start != self.start.replace(
            minute=0, second=0, microsecond=0
        ):
            raise ValueError("start must be an aware UTC time on the hour")
        lengths = {len(self.gust_mph), len(self.rain_in_hr), len(self.snow_in_hr)}
        if lengths != {len(self.wind_mph)}:
            raise ValueError("every hourly series must have the same length")

    @property
    def hours(self) -> int:
        return len(self.wind_mph)

    def has_usable_hour(self) -> bool:
        """True if any hour can be classified: wind, rain and snow present (gusts optional)."""
        return any(
            weather_sample(wind_mph=wind, gust_mph=gust, rain_in_hr=rain, snow_in_hr=snow)
            is not None
            for wind, gust, rain, snow in zip(
                self.wind_mph, self.gust_mph, self.rain_in_hr, self.snow_in_hr, strict=True
            )
        )


@dataclass(frozen=True, slots=True)
class Town:
    name: str
    # State or province code; empty where the source has no short code.
    region: str
    position: LatLon
    population: int


class RoutingProvider(Protocol):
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
        """Truck routes in the provider's order; `via` is a point the route must pass near."""
        ...


class PlaceSearchProvider(Protocol):
    def search(self, *, text: str, limit: int) -> tuple[PlaceSuggestion, ...]: ...


class WeatherProvider(Protocol):
    @property
    def max_places_per_request(self) -> int: ...

    def last_forecast_hour(self) -> datetime:
        """The latest hourly stamp that may be requested now (aware UTC)."""
        ...

    def hourly(
        self, *, places: Sequence[LatLon], start: datetime, hours: int
    ) -> tuple[HourlyForecast | None, ...]:
        """One request; results in request order, None for a place with no usable hour."""
        ...


class TownIndex(Protocol):
    def nearest(self, *, position: LatLon, within_miles: float) -> tuple[Town, float] | None:
        """The closest town within the radius, with its distance in miles."""
        ...

    def within(self, *, position: LatLon, miles: float) -> tuple[tuple[Town, float], ...]:
        """Every town within the radius, nearest first, with distances in miles."""
        ...
