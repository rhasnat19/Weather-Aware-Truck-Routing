import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


@dataclass(frozen=True, slots=True)
class Band:
    """Values below upper (or equal to it when inclusive) take this level."""

    upper: float
    level: RiskLevel
    inclusive: bool = False


# A shared edge takes the more severe band, except rain 1.00 and snow 3.0, which stay Severe.
WIND_MPH_BANDS = (
    Band(25, RiskLevel.LOW),
    Band(35, RiskLevel.MODERATE),
    Band(45, RiskLevel.HIGH),
    Band(55, RiskLevel.SEVERE),
)
RAIN_IN_HR_BANDS = (
    Band(0.10, RiskLevel.LOW),
    Band(0.25, RiskLevel.MODERATE),
    Band(0.50, RiskLevel.HIGH),
    Band(1.00, RiskLevel.SEVERE, inclusive=True),
)
SNOW_IN_HR_BANDS = (
    Band(0.5, RiskLevel.LOW),
    Band(1.0, RiskLevel.MODERATE),
    Band(2.0, RiskLevel.HIGH),
    Band(3.0, RiskLevel.SEVERE, inclusive=True),
)


def classify(value: float, bands: Sequence[Band]) -> RiskLevel:
    for band in bands:
        if value < band.upper or (band.inclusive and value == band.upper):
            return band.level
    return RiskLevel.NO_TRAVEL


def classify_wind(mph: float) -> RiskLevel:
    return classify(mph, WIND_MPH_BANDS)


def classify_rain(in_hr: float) -> RiskLevel:
    return classify(in_hr, RAIN_IN_HR_BANDS)


def classify_snow(in_hr: float) -> RiskLevel:
    return classify(in_hr, SNOW_IN_HR_BANDS)


@dataclass(frozen=True, slots=True)
class LoadRule:
    """Sustained wind in [min_wind_mph, below_wind_mph) with a load over over_load_lb."""

    min_wind_mph: float
    below_wind_mph: float
    over_load_lb: int
    level: RiskLevel
    reason: str


LOAD_RULES = (
    LoadRule(55, math.inf, 0, RiskLevel.NO_TRAVEL, "Wind 55 mph or more"),
    LoadRule(
        45, 55, 30_000, RiskLevel.NO_TRAVEL, "Wind 45\N{EN DASH}54 mph with load over 30,000 lb"
    ),
    LoadRule(35, 45, 40_000, RiskLevel.SEVERE, "Wind 35\N{EN DASH}44 mph with load over 40,000 lb"),
)


def matching_load_rule(*, wind_mph: float, load_lb: int) -> LoadRule | None:
    return next(
        (
            rule
            for rule in LOAD_RULES
            if rule.min_wind_mph <= wind_mph < rule.below_wind_mph and load_lb > rule.over_load_lb
        ),
        None,
    )


@dataclass(frozen=True, slots=True)
class WeatherSample:
    """One forecast hour at one place, in API units."""

    wind_mph: float
    gust_mph: float | None
    rain_in_hr: float
    snow_in_hr: float

    def __post_init__(self) -> None:
        values = [self.wind_mph, self.rain_in_hr, self.snow_in_hr]
        if self.gust_mph is not None:
            values.append(self.gust_mph)
        if not all(math.isfinite(v) and v >= 0 for v in values):
            raise ValueError("weather values must be finite and not negative")


def _usable(value: float | None) -> float | None:
    return value if value is not None and math.isfinite(value) and value >= 0 else None


def weather_sample(
    *,
    wind_mph: float | None,
    gust_mph: float | None,
    rain_in_hr: float | None,
    snow_in_hr: float | None,
) -> WeatherSample | None:
    """A sample from raw values; None if wind, rain or snow is unusable; a bad gust is dropped."""
    wind, rain, snow = _usable(wind_mph), _usable(rain_in_hr), _usable(snow_in_hr)
    if wind is None or rain is None or snow is None:
        return None
    return WeatherSample(
        wind_mph=wind, gust_mph=_usable(gust_mph), rain_in_hr=rain, snow_in_hr=snow
    )


@dataclass(frozen=True, slots=True)
class Condition:
    name: str
    no_travel_reason: str


WIND = Condition("Wind", "Wind 55 mph or more")
RAIN = Condition("Rain", "Rain over 1.00 in/hr")
SNOW = Condition("Snow", "Snow over 3.0 in/hr")
ALL_BELOW_THRESHOLDS = "All below thresholds"


@dataclass(frozen=True, slots=True)
class Classification:
    """Each condition's own level, the load rule that matched, and what they add up to."""

    wind_level: RiskLevel
    rain_level: RiskLevel
    snow_level: RiskLevel
    load_rule: LoadRule | None

    @property
    def weather_level(self) -> RiskLevel:
        return max(self.wind_level, self.rain_level, self.snow_level)

    @property
    def level(self) -> RiskLevel:
        if self.load_rule is None:
            return self.weather_level
        return max(self.weather_level, self.load_rule.level)

    @property
    def reason(self) -> str:
        worst = self.weather_level
        # The load rule explains the level only when it raised it.
        if self.load_rule is not None and self.load_rule.level > worst:
            return self.load_rule.reason
        if worst is RiskLevel.LOW:
            return ALL_BELOW_THRESHOLDS
        by_condition = ((WIND, self.wind_level), (RAIN, self.rain_level), (SNOW, self.snow_level))
        tied = [condition for condition, level in by_condition if level is worst]
        if worst is RiskLevel.NO_TRAVEL:
            phrases = [tied[0].no_travel_reason]
            phrases += [_lower_first(c.no_travel_reason) for c in tied[1:]]
            return _join(phrases)
        names = [tied[0].name, *(c.name.lower() for c in tied[1:])]
        return f"{_join(names)} in {worst.name.title()} band"


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def _join(items: Sequence[str]) -> str:
    if len(items) == 1:
        return items[0]
    return f"{', '.join(items[:-1])} and {items[-1]}"


def classify_sample(sample: WeatherSample, *, load_lb: int) -> Classification:
    """Wind, rain and snow bands, worst of the three, then the load rules, which only raise it."""
    return Classification(
        wind_level=classify_wind(sample.wind_mph),
        rain_level=classify_rain(sample.rain_in_hr),
        snow_level=classify_snow(sample.snow_in_hr),
        load_rule=matching_load_rule(wind_mph=sample.wind_mph, load_lb=load_lb),
    )
