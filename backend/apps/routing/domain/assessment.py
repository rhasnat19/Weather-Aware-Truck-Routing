from dataclasses import dataclass
from enum import StrEnum

from apps.routing.domain.plan import Weather
from apps.routing.domain.risk import RiskLevel, WeatherSample, classify_sample


class NoForecastReason(StrEnum):
    """Why a checkpoint or slider hour has no forecast; the value is the display sentence."""

    BEYOND_HORIZON = "ETA is beyond the forecast horizon"
    NOT_PUBLISHED = "No forecast published for this hour"
    UNAVAILABLE = "Forecast unavailable"


@dataclass(frozen=True, slots=True)
class Assessment:
    """The weather, risk level and reason fields of a Checkpoint or TruckHour."""

    weather: Weather | None
    risk_level: RiskLevel | None
    reason: str


def assess(
    sample: WeatherSample | None, *, load_lb: int, missing_reason: NoForecastReason
) -> Assessment:
    """Classify one forecast hour for the planned load; no sample is "no forecast", never Low."""
    if sample is None:
        return Assessment(weather=None, risk_level=None, reason=missing_reason.value)
    classification = classify_sample(sample, load_lb=load_lb)
    weather = Weather(
        wind_mph=sample.wind_mph,
        gust_mph=sample.gust_mph,
        rain_in_hr=sample.rain_in_hr,
        snow_in_hr=sample.snow_in_hr,
        wind_level=classification.wind_level,
        rain_level=classification.rain_level,
        snow_level=classification.snow_level,
    )
    return Assessment(
        weather=weather, risk_level=classification.level, reason=classification.reason
    )
