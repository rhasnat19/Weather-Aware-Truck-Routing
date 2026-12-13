from dataclasses import dataclass
from datetime import datetime
from enum import IntEnum, StrEnum

from apps.routing.domain.geometry import LonLat
from apps.routing.domain.risk import RiskLevel

# Slider hours 0-48 after departure.
SLIDER_HOURS = 49
# The brief asks for three route options.
MAX_ROUTES = 3
# Bounds the heatmap's weather lookups, which share the plan's weather-place limit with checkpoints.
MAX_HEAT_CELLS = 150


class CheckpointInterval(IntEnum):
    MILES_10 = 10
    MILES_25 = 25
    MILES_50 = 50


class RecommendationStatus(StrEnum):
    RECOMMENDED = "recommended"
    PROVISIONAL = "provisional"
    NO_CLEAR_ROUTE = "no_clear_route"


class DecidedBy(StrEnum):
    """Ranking criteria, in the order they are compared."""

    NO_TRAVEL_MILES = "no_travel_miles"
    SEVERE_MILES = "severe_miles"
    HIGH_MILES = "high_miles"
    AVERAGE_RISK = "average_risk"
    TRAVEL_TIME = "travel_time"
    PROVIDER_ORDER = "provider_order"


@dataclass(frozen=True, slots=True)
class NearbyPlace:
    name: str
    distance_miles: float


@dataclass(frozen=True, slots=True)
class Weather:
    wind_mph: float
    gust_mph: float | None
    rain_in_hr: float
    snow_in_hr: float
    wind_level: RiskLevel
    rain_level: RiskLevel
    snow_level: RiskLevel


@dataclass(frozen=True, slots=True)
class Checkpoint:
    mile: float
    lat: float
    lon: float
    eta: datetime
    place: NearbyPlace | None
    span_start_mile: float
    span_end_mile: float
    geometry_start: int
    geometry_end: int
    weather: Weather | None
    risk_level: RiskLevel | None
    reason: str


@dataclass(frozen=True, slots=True)
class TruckHour:
    mile: float
    lat: float
    lon: float
    arrived: bool
    place: NearbyPlace | None
    checkpoint_index: int
    weather: Weather | None
    risk_level: RiskLevel | None
    reason: str


@dataclass(frozen=True, slots=True)
class MilesByLevel:
    low: float
    moderate: float
    high: float
    severe: float
    no_travel: float
    unknown: float


@dataclass(frozen=True, slots=True)
class RouteOption:
    id: str
    rank: int
    name: str | None
    distance_miles: float
    travel_time_s: int
    arrival_time: datetime
    geometry: tuple[LonLat, ...]
    miles_by_level: MilesByLevel
    average_risk: float | None
    checkpoints: tuple[Checkpoint, ...]
    hourly: tuple[TruckHour, ...]


@dataclass(frozen=True, slots=True)
class Recommendation:
    route_id: str
    status: RecommendationStatus
    decided_by: DecidedBy | None
    winner_value: float | None
    runner_up_value: float | None
    runner_up_route_id: str | None
    fastest_route_id: str
    extra_travel_time_s: int


@dataclass(frozen=True, slots=True)
class HeatCell:
    lat: float
    lon: float
    fade: float
    levels: tuple[RiskLevel | None, ...]


@dataclass(frozen=True, slots=True)
class Heatmap:
    # One past the last slider hour any cell has a level for (past the horizon, or not fetched).
    available_hours: int
    cell_spacing_deg: float
    cells: tuple[HeatCell, ...]


@dataclass(frozen=True, slots=True)
class Attribution:
    label: str
    url: str


@dataclass(frozen=True, slots=True)
class RoutePlan:
    departure_time: datetime
    load_weight_lb: int
    checkpoint_interval_miles: CheckpointInterval
    recommendation: Recommendation
    routes: tuple[RouteOption, ...]
    heatmap: Heatmap
    attributions: tuple[Attribution, ...]
