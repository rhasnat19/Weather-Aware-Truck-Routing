import math
import unicodedata
from datetime import UTC, datetime, timedelta
from typing import Any, ClassVar, TypedDict

from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field, extend_schema_serializer
from rest_framework import serializers

from apps.routing.domain.geometry import LatLon, haversine_miles
from apps.routing.domain.places import MAX_PLACE_SUGGESTIONS, PlaceSuggestion
from apps.routing.domain.plan import (
    MAX_HEAT_CELLS,
    MAX_ROUTES,
    SLIDER_HOURS,
    Attribution,
    Checkpoint,
    CheckpointInterval,
    DecidedBy,
    HeatCell,
    Heatmap,
    MilesByLevel,
    NearbyPlace,
    Recommendation,
    RecommendationStatus,
    RouteOption,
    RoutePlan,
    TruckHour,
    Weather,
)
from apps.routing.domain.risk import RiskLevel

# Input bounds; see Assumptions and API in the README.
MIN_TRIP_MILES = 1.0
MAX_DEPARTURE_PAST = timedelta(minutes=15)
MAX_DEPARTURE_AHEAD = timedelta(days=14)
MAX_LOAD_WEIGHT_LB = 80_000
MIN_QUERY_LENGTH = 3
MAX_QUERY_LENGTH = 80


def _label(value: str) -> str:
    return value.replace("_", " ").capitalize()


# One constant per enum for the fields and ENUM_NAME_OVERRIDES, which hashes value and label.
RISK_LEVEL_CHOICES = tuple((level.name.lower(), _label(level.name.lower())) for level in RiskLevel)
RECOMMENDATION_STATUS_CHOICES = tuple((s.value, _label(s.value)) for s in RecommendationStatus)
DECIDED_BY_CHOICES = tuple((c.value, _label(c.value)) for c in DecidedBy)
CHECKPOINT_INTERVAL_CHOICES = tuple((i.value, f"{i.value} miles") for i in CheckpointInterval)


@extend_schema_field(OpenApiTypes.DOUBLE)
class FiniteFloatField(serializers.Field[float, float, float, object]):
    """Output-only number that refuses NaN and infinity, optionally rounded."""

    decimals: ClassVar[int | None] = None

    def to_representation(self, value: float) -> float:
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("refusing to serialize a non-finite number")
        return number if self.decimals is None else round(number, self.decimals)


class CoordinateField(FiniteFloatField):
    decimals = 5


class LevelMilesField(FiniteFloatField):
    decimals = 1


class AverageRiskField(FiniteFloatField):
    decimals = 2


class RiskLevelField(serializers.ChoiceField):
    """Writes the ordered RiskLevel as its string value."""

    def to_representation(self, value: object) -> str:
        if not isinstance(value, int):
            raise TypeError(f"expected a RiskLevel, got {type(value).__name__}")
        return RiskLevel(value).name.lower()


class AwareDateTimeField(serializers.DateTimeField):
    """Input datetime with a UTC offset, read to the second; plain DRF reads naive as UTC."""

    default_error_messages: ClassVar = {
        **serializers.DateTimeField.default_error_messages,
        "naive": "Include a UTC offset, e.g. 2026-12-14T12:00:00Z or 2026-12-14T06:00:00-06:00.",
    }

    def enforce_timezone(self, value: datetime) -> datetime:
        if timezone.is_naive(value):
            self.fail("naive")
        try:
            # A fraction of a second is dropped, so every time in a plan is a whole second.
            return value.astimezone(UTC).replace(microsecond=0)
        except OverflowError:
            self.fail("overflow")


def _utc_datetime(help_text: str) -> serializers.DateTimeField:
    return serializers.DateTimeField(default_timezone=UTC, help_text=help_text)


type FieldMap = dict[str, serializers.Field[Any, Any, Any, Any]]


def _with_label(fields: FieldMap, help_text: str) -> FieldMap:
    # A declared attribute named "label" would shadow Field.label.
    fields["label"] = serializers.CharField(help_text=help_text)
    return fields


# Requests


class LatLonSerializer(serializers.Serializer[LatLon]):
    lat = serializers.FloatField(
        min_value=-90, max_value=90, help_text="Latitude in decimal degrees (WGS84), -90 to 90."
    )
    lon = serializers.FloatField(
        min_value=-180,
        max_value=180,
        help_text="Longitude in decimal degrees (WGS84), -180 to 180.",
    )

    def validate(self, attrs: dict[str, float]) -> LatLon:
        return LatLon(lat=attrs["lat"], lon=attrs["lon"])


class RoutePlanParams(TypedDict):
    origin: LatLon
    destination: LatLon
    departure_time: datetime
    load_weight_lb: int
    checkpoint_interval_miles: CheckpointInterval


# COMPONENT_SPLIT_REQUEST appends "Request", so the component is RoutePlanRequest.
@extend_schema_serializer(component_name="RoutePlan")
class RoutePlanRequestSerializer(serializers.Serializer[object]):
    origin = LatLonSerializer(help_text="Start of the trip.")
    destination = LatLonSerializer(help_text="End of the trip; at least 1 mile from the origin.")
    departure_time = AwareDateTimeField(
        help_text=(
            "Planned departure, ISO 8601 with an explicit UTC offset, e.g. 2026-12-14T12:00:00Z. "
            "A value without an offset is rejected. At most 15 minutes in the past and 14 days "
            "ahead."
        )
    )
    load_weight_lb = serializers.IntegerField(
        min_value=1,
        max_value=MAX_LOAD_WEIGHT_LB,
        error_messages={
            "max_value": (
                f"Over the {MAX_LOAD_WEIGHT_LB:,} lb federal gross limit. Heavier loads need a "
                "state oversize permit, which this app does not plan."
            )
        },
        help_text=(
            f"Cargo weight in pounds, 1 to {MAX_LOAD_WEIGHT_LB:,} (the load, not gross vehicle "
            f"weight). The ceiling is the {MAX_LOAD_WEIGHT_LB:,} lb federal gross vehicle limit "
            "applied to the load alone; a heavier load is refused."
        ),
    )
    checkpoint_interval_miles = serializers.ChoiceField(
        choices=CHECKPOINT_INTERVAL_CHOICES,
        error_messages={"invalid_choice": "Choose 10, 25 or 50."},
        help_text="Miles between weather checkpoints: 10, 25 or 50.",
    )

    def _now(self) -> datetime:
        now = self.context.get("now")
        return now if isinstance(now, datetime) else timezone.now()

    def validate_departure_time(self, value: datetime) -> datetime:
        # To the second, like the departure, so a fraction never moves a bound.
        now = self._now().replace(microsecond=0)
        if value < now - MAX_DEPARTURE_PAST:
            raise serializers.ValidationError("Departure can be at most 15 minutes in the past.")
        if value > now + MAX_DEPARTURE_AHEAD:
            raise serializers.ValidationError("Departure can be at most 14 days ahead.")
        return value

    def validate_checkpoint_interval_miles(self, value: int) -> CheckpointInterval:
        return CheckpointInterval(value)

    def validate(self, attrs: RoutePlanParams) -> RoutePlanParams:
        if haversine_miles(attrs["origin"], attrs["destination"]) < MIN_TRIP_MILES:
            raise serializers.ValidationError(
                "Origin and destination must be at least 1 mile apart."
            )
        return attrs


class PlaceSearchQuerySerializer(serializers.Serializer[object]):
    q = serializers.CharField(
        min_length=MIN_QUERY_LENGTH,
        max_length=MAX_QUERY_LENGTH,
        help_text=(
            "Place name or address, 3 to 80 characters after trimming; no control characters. "
            "Searches the US, Canada and Mexico."
        ),
    )

    def validate_q(self, value: str) -> str:
        if any(unicodedata.category(char) == "Cc" for char in value):
            raise serializers.ValidationError("Remove control characters such as line breaks.")
        return value


# Responses


class PlaceSuggestionSerializer(serializers.Serializer[PlaceSuggestion]):
    lat = CoordinateField(help_text="Latitude in decimal degrees (WGS84), 5 decimals.")
    lon = CoordinateField(help_text="Longitude in decimal degrees (WGS84), 5 decimals.")

    def get_fields(self) -> FieldMap:
        fields = _with_label(super().get_fields(), "Display label, e.g. Dallas, TX, United States.")
        return {name: fields[name] for name in ("label", "lat", "lon")}


class PlaceSearchResultsSerializer(serializers.Serializer[dict[str, list[PlaceSuggestion]]]):
    results = PlaceSuggestionSerializer(
        many=True, help_text=f"At most {MAX_PLACE_SUGGESTIONS} suggestions, best first."
    )


class NearbyPlaceSerializer(serializers.Serializer[NearbyPlace]):
    name = serializers.CharField(help_text="Nearest known town, e.g. Springfield, IL.")
    distance_miles = FiniteFloatField(help_text="Straight-line distance to that town, in miles.")


class WeatherSerializer(serializers.Serializer[Weather]):
    wind_mph = FiniteFloatField(help_text="Sustained wind in mph; the value the wind level uses.")
    gust_mph = FiniteFloatField(
        allow_null=True, help_text="Wind gusts in mph, shown as context only; null when unknown."
    )
    rain_in_hr = FiniteFloatField(help_text="Rain plus showers, inches per hour.")
    snow_in_hr = FiniteFloatField(
        help_text="Snowfall in inches of snow per hour (not liquid equivalent)."
    )
    wind_level = RiskLevelField(
        choices=RISK_LEVEL_CHOICES, help_text="The wind's own band, before load rules."
    )
    rain_level = RiskLevelField(
        choices=RISK_LEVEL_CHOICES, help_text="The rain's own band, before load rules."
    )
    snow_level = RiskLevelField(
        choices=RISK_LEVEL_CHOICES, help_text="The snow's own band, before load rules."
    )


class CheckpointSerializer(serializers.Serializer[Checkpoint]):
    mile = FiniteFloatField(help_text="Distance from the origin along the route, in miles.")
    lat = CoordinateField(help_text="Latitude in decimal degrees (WGS84), 5 decimals.")
    lon = CoordinateField(help_text="Longitude in decimal degrees (WGS84), 5 decimals.")
    eta = _utc_datetime(
        "Departure plus the routing provider's drive time to this point (no rest breaks), "
        "ISO 8601 UTC."
    )
    place = NearbyPlaceSerializer(allow_null=True, help_text="Nearest known town; null if unknown.")
    span_start_mile = FiniteFloatField(
        help_text=(
            "Start of the stretch this checkpoint stands for (halfway back to the previous "
            "checkpoint), in miles. Spans tile [0, distance_miles] with no gap or overlap."
        )
    )
    span_end_mile = FiniteFloatField(
        help_text="End of the stretch (halfway on to the next checkpoint), in miles."
    )
    geometry_start = serializers.IntegerField(
        min_value=0,
        help_text=(
            "Inclusive index into the route's geometry where the stretch starts; 0 for the first "
            "checkpoint, and equal to the previous checkpoint's geometry_end. "
            "geometry.slice(geometry_start, geometry_end + 1) is the stretch's line."
        ),
    )
    geometry_end = serializers.IntegerField(
        min_value=1,
        help_text=(
            "Inclusive index into the route's geometry where the stretch ends; len(geometry) - 1 "
            "for the last checkpoint. Every stretch has at least two points."
        ),
    )
    weather = WeatherSerializer(
        allow_null=True, help_text="Forecast for the hour the truck arrives; null = no forecast."
    )
    risk_level = RiskLevelField(
        choices=RISK_LEVEL_CHOICES,
        allow_null=True,
        help_text="Worst of wind, rain and snow, then the load rules; null = no forecast.",
    )
    reason = serializers.CharField(
        help_text="One display sentence for the level, e.g. Wind in High band."
    )


class TruckHourSerializer(serializers.Serializer[TruckHour]):
    mile = FiniteFloatField(
        help_text="Where the truck is, in miles from the origin; distance_miles once arrived."
    )
    lat = CoordinateField(help_text="Latitude of the truck; the destination once arrived.")
    lon = CoordinateField(help_text="Longitude of the truck; the destination once arrived.")
    arrived = serializers.BooleanField(help_text="True once this hour is at or past travel time.")
    place = NearbyPlaceSerializer(allow_null=True, help_text="Nearest known town; null if unknown.")
    checkpoint_index = serializers.IntegerField(
        min_value=0,
        help_text="Index into checkpoints of the nearest checkpoint; the last one once arrived.",
    )
    weather = WeatherSerializer(
        allow_null=True,
        help_text="Forecast at that nearest checkpoint for this hour; null = no forecast.",
    )
    risk_level = RiskLevelField(
        choices=RISK_LEVEL_CHOICES,
        allow_null=True,
        help_text="Classified with the same rules and load as a checkpoint; null = no forecast.",
    )
    reason = serializers.CharField(
        help_text=(
            "As for a checkpoint. When risk_level is null: 'Forecast unavailable' if the forecast "
            "for the nearest checkpoint's place could not be fetched; 'No forecast published for "
            "this hour' if that forecast has no value for this hour, including hours past the "
            "forecast horizon."
        )
    )


class MilesByLevelSerializer(serializers.Serializer[MilesByLevel]):
    low = LevelMilesField(
        help_text="Miles at Low, rounded to 0.1; a stretch that exists reports at least 0.1."
    )
    moderate = LevelMilesField(
        help_text="Miles at Moderate, rounded to 0.1; a stretch that exists reports at least 0.1."
    )
    high = LevelMilesField(
        help_text="Miles at High, rounded to 0.1; a stretch that exists reports at least 0.1."
    )
    severe = LevelMilesField(
        help_text="Miles at Severe, rounded to 0.1; a stretch that exists reports at least 0.1."
    )
    no_travel = LevelMilesField(
        help_text="Miles at No Travel, rounded to 0.1; a stretch that exists reports at least 0.1."
    )
    unknown = LevelMilesField(
        help_text=(
            "Miles with no forecast, rounded to 0.1; a stretch that exists reports at least 0.1."
        )
    )


class RouteOptionSerializer(serializers.Serializer[RouteOption]):
    id = serializers.CharField(help_text="A, B or C, in the routing provider's order.")
    rank = serializers.IntegerField(min_value=1, max_value=MAX_ROUTES, help_text="1 = best.")
    name = serializers.CharField(
        allow_null=True,
        help_text="e.g. Via Tulsa & St. Louis; null when no town names are available.",
    )
    distance_miles = FiniteFloatField(help_text="Route length in miles.")
    travel_time_s = serializers.IntegerField(
        min_value=0, help_text="Drive time in seconds (no rest breaks)."
    )
    arrival_time = _utc_datetime("Departure plus travel time, ISO 8601 UTC.")
    geometry = serializers.ListField(
        child=serializers.ListField(child=CoordinateField(), min_length=2, max_length=2),
        min_length=2,
        help_text=(
            "The route line as [lon, lat] pairs (5 decimals), simplified to about 50 m and sent "
            "once. Every span boundary is a vertex; see Checkpoint.geometry_start."
        ),
    )
    miles_by_level = MilesByLevelSerializer(
        help_text="Miles at each level; the six values sum to distance_miles within rounding."
    )
    average_risk = AverageRiskField(
        allow_null=True,
        help_text=(
            "Distance-weighted mean of the numeric levels (0 low to 4 no_travel) over miles with "
            "a forecast, 2 decimals; null when no mile has a forecast."
        ),
    )
    checkpoints = CheckpointSerializer(
        many=True, help_text="Mile 0, every checkpoint interval, and the destination."
    )
    hourly = TruckHourSerializer(
        many=True,
        help_text=f"Exactly {SLIDER_HOURS} entries: the truck h hours after departure, index = h.",
    )


class RecommendationSerializer(serializers.Serializer[Recommendation]):
    route_id = serializers.CharField(help_text="The rank-1 route.")
    status = serializers.ChoiceField(
        choices=RECOMMENDATION_STATUS_CHOICES,
        help_text=(
            "no_clear_route when the best route still has No Travel miles; else provisional when "
            "it has miles with no forecast; else recommended."
        ),
    )
    decided_by = serializers.ChoiceField(
        choices=DECIDED_BY_CHOICES,
        allow_null=True,
        help_text=(
            "First ranking criterion on which the top two routes differ; null when there is "
            "only one route."
        ),
    )
    winner_value = FiniteFloatField(
        allow_null=True,
        help_text=(
            "The rank-1 route's value on decided_by: miles for *_miles, the 0-4 average for "
            "average_risk, seconds for travel_time, 1-based position for provider_order. Null "
            "only when there is one route."
        ),
    )
    runner_up_value = FiniteFloatField(
        allow_null=True,
        help_text=(
            "The rank-2 route's value on decided_by, in the same units. Null when there is one "
            "route, or when decided_by is average_risk and the rank-2 route has no forecast at "
            "all (a route with an average always ranks above one without)."
        ),
    )
    runner_up_route_id = serializers.CharField(
        allow_null=True, help_text="The rank-2 route; null when there is only one route."
    )
    fastest_route_id = serializers.CharField(help_text="The route with the shortest travel time.")
    extra_travel_time_s = serializers.IntegerField(
        min_value=0,
        help_text=(
            "Recommended route's travel time minus the fastest route's, in seconds; 0 when it is "
            "the fastest."
        ),
    )


class HeatCellSerializer(serializers.Serializer[HeatCell]):
    lat = CoordinateField(help_text="Cell centre latitude on the lattice, 5 decimals.")
    lon = CoordinateField(help_text="Cell centre longitude on the lattice, 5 decimals.")
    fade = FiniteFloatField(
        help_text="Weight in (0, 1]: 1 within 30 miles of a route, falling towards 50 miles."
    )
    levels = serializers.ListField(
        child=serializers.IntegerField(min_value=0, max_value=4, allow_null=True),
        min_length=SLIDER_HOURS,
        max_length=SLIDER_HOURS,
        help_text=(
            "One entry per slider hour 0-48: 0 low, 1 moderate, 2 high, 3 severe, 4 no_travel, "
            "already classified for the planned load; null = no forecast."
        ),
    )


class HeatmapSerializer(serializers.Serializer[Heatmap]):
    available_hours = serializers.IntegerField(
        min_value=0,
        max_value=SLIDER_HOURS,
        help_text=(
            "One past the last slider hour for which any cell has a level; 0 if none has. From "
            "that hour on no cell has a forecast, either because the hour is past the forecast "
            "horizon or because the cell forecasts could not be fetched. Earlier hours can still "
            "have cells with a null level."
        ),
    )
    cell_spacing_deg = FiniteFloatField(
        help_text="Lattice step in degrees: 0.25, 0.5, 0.75 or 1.0."
    )
    cells = HeatCellSerializer(many=True, help_text=f"Corridor cells, at most {MAX_HEAT_CELLS}.")


class AttributionSerializer(serializers.Serializer[Attribution]):
    url = serializers.URLField(help_text="Link for the credit.")

    def get_fields(self) -> FieldMap:
        fields = _with_label(super().get_fields(), "Credit text to show under the map.")
        return {name: fields[name] for name in ("label", "url")}


class RoutePlanSerializer(serializers.Serializer[RoutePlan]):
    departure_time = _utc_datetime("The requested departure, ISO 8601 UTC.")
    load_weight_lb = serializers.IntegerField(help_text="The requested load, in pounds.")
    checkpoint_interval_miles = serializers.ChoiceField(
        choices=CHECKPOINT_INTERVAL_CHOICES, help_text="The requested checkpoint interval, miles."
    )
    recommendation = RecommendationSerializer(help_text="The verdict.")
    routes = RouteOptionSerializer(
        many=True, help_text="1 to 3 routes in the routing provider's order (A, B, C)."
    )
    heatmap = HeatmapSerializer(help_text="Corridor risk for slider hours 0-48.")
    attributions = AttributionSerializer(
        many=True, help_text="Data-source credits to show under the map."
    )
