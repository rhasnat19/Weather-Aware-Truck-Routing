"""Forecasts by place and step for FakeWeather; None is no forecast for that place and hour."""

import math
from dataclasses import dataclass
from datetime import datetime

from apps.routing.domain.geometry import LatLon
from apps.routing.domain.risk import WeatherSample


@dataclass(frozen=True, slots=True)
class Steady:
    """One sample everywhere up to a horizon, except at listed places and west of a meridian."""

    horizon_end: datetime
    sample: WeatherSample
    # Places as the weather provider is asked for them, that is snapped.
    at: tuple[tuple[LatLon, WeatherSample | None], ...] = ()
    silent_west_of: float = -math.inf

    def __call__(self, place: LatLon, step: datetime) -> WeatherSample | None:
        if step > self.horizon_end or place.lon < self.silent_west_of:
            return None
        return next((sample for spot, sample in self.at if spot == place), self.sample)


@dataclass(frozen=True, slots=True)
class Weatherman:
    """A forecast that varies with place and hour, up to a horizon; None past it."""

    horizon_end: datetime
    silent_west_of: float = -math.inf

    def __call__(self, place: LatLon, step: datetime) -> WeatherSample | None:
        if step > self.horizon_end or place.lon < self.silent_west_of:
            return None
        hours = step.timestamp() / 3600
        return WeatherSample(
            wind_mph=20 + 30 * (0.5 + 0.5 * math.sin(place.lat * 3 + hours * 0.2)),
            gust_mph=None if int(hours) % 5 == 0 else 60.0,
            rain_in_hr=max(0.0, 0.9 * math.sin(place.lon * 2 + hours * 0.1)),
            snow_in_hr=max(0.0, 3.6 * math.sin(place.lat + place.lon + hours * 0.05) - 1.0),
        )
