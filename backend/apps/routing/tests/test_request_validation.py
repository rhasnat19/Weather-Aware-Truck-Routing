import math
from datetime import UTC, datetime, timedelta

import pytest

from apps.core.exceptions import flatten_errors
from apps.routing.domain.geometry import EARTH_RADIUS_MILES, LatLon
from apps.routing.domain.plan import CheckpointInterval
from apps.routing.serializers import PlaceSearchQuerySerializer, RoutePlanRequestSerializer

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
MILES_PER_DEGREE_LAT = math.pi * EARTH_RADIUS_MILES / 180


def plan_body(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "origin": {"lat": 41.87811, "lon": -87.6298},
        "destination": {"lat": 38.627, "lon": -90.1994},
        "departure_time": "2026-12-14T13:00:00Z",
        "load_weight_lb": 42_000,
        "checkpoint_interval_miles": 25,
    }
    body.update(overrides)
    return body


def plan_errors(body: dict[str, object]) -> dict[str, list[str]]:
    serializer = RoutePlanRequestSerializer(data=body, context={"now": NOW})
    serializer.is_valid()
    return flatten_errors(serializer.errors)


def iso(moment: datetime) -> str:
    return moment.isoformat().replace("+00:00", "Z")


@pytest.mark.parametrize(
    ("field", "value", "valid"),
    [
        ("lat", -90, True),
        ("lat", -90.0001, False),
        ("lat", 90, True),
        ("lat", 90.0001, False),
        ("lon", -180, True),
        ("lon", -180.0001, False),
        ("lon", 180, True),
        ("lon", 180.0001, False),
        ("lat", "nan", False),
        ("lat", "NaN", False),
        ("lon", "inf", False),
        ("lon", "-inf", False),
        ("lat", "Infinity", False),
        ("lat", "north", False),
        ("lat", None, False),
    ],
    ids=lambda v: repr(v),
)
def test_origin_coordinate_bounds(field: str, value: object, valid: bool) -> None:
    errors = plan_errors(plan_body(origin={"lat": 41.87811, "lon": -87.6298, field: value}))

    assert (f"origin.{field}" not in errors) is valid


@pytest.mark.parametrize(
    ("value", "valid"),
    [
        (0, False),
        (1, True),
        (40_000, True),
        (80_000, True),
        (80_001, False),
        (-1, False),
        (1.5, False),
        ("heavy", False),
        (None, False),
    ],
    ids=lambda v: repr(v),
)
def test_load_weight_bounds(value: object, valid: bool) -> None:
    errors = plan_errors(plan_body(load_weight_lb=value))

    assert ("load_weight_lb" not in errors) is valid


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (0, "Ensure this value is greater than or equal to 1."),
        (
            80_001,
            "Over the 80,000 lb federal gross limit. Heavier loads need a state oversize "
            "permit, which this app does not plan.",
        ),
    ],
    ids=["below-1-lb", "over-80000-lb"],
)
def test_load_weight_bound_messages(value: int, message: str) -> None:
    errors = plan_errors(plan_body(load_weight_lb=value))

    assert errors["load_weight_lb"] == [message]


@pytest.mark.parametrize(
    ("value", "valid"),
    [
        (10, True),
        (25, True),
        (50, True),
        (0, False),
        (20, False),
        (100, False),
        (25.5, False),
        ("25.0", False),
        (None, False),
    ],
    ids=lambda v: repr(v),
)
def test_checkpoint_interval_is_10_25_or_50(value: object, valid: bool) -> None:
    errors = plan_errors(plan_body(checkpoint_interval_miles=value))

    assert ("checkpoint_interval_miles" not in errors) is valid


def test_bad_interval_message_does_not_echo_input() -> None:
    errors = plan_errors(plan_body(checkpoint_interval_miles="<script>"))

    assert errors["checkpoint_interval_miles"] == ["Choose 10, 25 or 50."]


@pytest.mark.parametrize(
    ("value", "valid"),
    [
        (iso(NOW - timedelta(minutes=15)), True),
        (iso(NOW - timedelta(minutes=15, seconds=1)), False),
        (iso(NOW), True),
        (iso(NOW + timedelta(days=14)), True),
        (iso(NOW + timedelta(days=14, seconds=1)), False),
        ("2026-12-14T07:00:00-05:00", True),
        ("2026-12-14T14:00:00+01:00", True),
    ],
    ids=["15min-past", "15min1s-past", "now", "14d-ahead", "14d1s-ahead", "minus-5h", "plus-1h"],
)
def test_departure_window(value: str, valid: bool) -> None:
    errors = plan_errors(plan_body(departure_time=value))

    assert ("departure_time" not in errors) is valid


@pytest.mark.parametrize(
    "value",
    ["2026-12-14T13:00:00", "2026-12-14 13:00", "2026-12-14"],
    ids=["naive-iso", "naive-space", "date-only"],
)
def test_naive_departure_is_rejected_not_read_as_utc(value: str) -> None:
    errors = plan_errors(plan_body(departure_time=value))

    assert errors["departure_time"] == [
        "Include a UTC offset, e.g. 2026-12-14T12:00:00Z or 2026-12-14T06:00:00-06:00."
    ]


@pytest.mark.parametrize("value", ["tomorrow", "", 1765717200], ids=["word", "empty", "epoch"])
def test_unparseable_departure_is_rejected(value: object) -> None:
    errors = plan_errors(plan_body(departure_time=value))

    assert "departure_time" in errors


def test_departure_that_overflows_in_utc_is_a_field_error() -> None:
    errors = plan_errors(plan_body(departure_time="0001-01-01T00:00:00+01:00"))

    assert errors["departure_time"] == ["Datetime value out of range."]


@pytest.mark.parametrize(
    ("miles_apart", "valid"),
    [(0.0, False), (0.99, False), (1.0, True), (1.01, True)],
    ids=["same-place", "0.99mi", "1.0mi", "1.01mi"],
)
def test_origin_and_destination_must_be_a_mile_apart(miles_apart: float, valid: bool) -> None:
    body = plan_body(
        origin={"lat": 40.0, "lon": -88.0},
        destination={"lat": 40.0 + miles_apart / MILES_PER_DEGREE_LAT, "lon": -88.0},
    )

    errors = plan_errors(body)

    assert ("non_field_errors" not in errors) is valid
    if not valid:
        assert errors["non_field_errors"] == [
            "Origin and destination must be at least 1 mile apart."
        ]


@pytest.mark.parametrize(
    "missing",
    ["origin", "destination", "departure_time", "load_weight_lb", "checkpoint_interval_miles"],
)
def test_every_plan_field_is_required(missing: str) -> None:
    body = plan_body()
    del body[missing]

    errors = plan_errors(body)

    assert errors[missing] == ["This field is required."]


def test_valid_plan_request_yields_domain_values_in_utc() -> None:
    serializer = RoutePlanRequestSerializer(
        data=plan_body(departure_time="2026-12-14T07:00:00-05:00"), context={"now": NOW}
    )

    assert serializer.is_valid(), serializer.errors
    assert serializer.validated_data == {
        "origin": LatLon(lat=41.87811, lon=-87.6298),
        "destination": LatLon(lat=38.627, lon=-90.1994),
        "departure_time": datetime(2026, 12, 14, 12, 0, tzinfo=UTC),
        "load_weight_lb": 42_000,
        "checkpoint_interval_miles": CheckpointInterval.MILES_25,
    }
    assert serializer.validated_data["departure_time"].tzinfo is UTC
    assert type(serializer.validated_data["checkpoint_interval_miles"]) is CheckpointInterval


@pytest.mark.parametrize(
    ("q", "valid"),
    [
        ("ab", False),
        ("abc", True),
        ("  ab  ", False),
        ("a" * 80, True),
        ("a" * 81, False),
        (" " + "a" * 80 + " ", True),
        ("", False),
        ("Montréal", True),
        ("St. John's, NL", True),
        ("Dal\nlas", False),
        ("Dal\tlas", False),
        ("Dal\rlas", False),
        ("Dal\x00las", False),
        ("Dal\x7flas", False),
        ("Dal\x85las", False),
    ],
    ids=lambda v: repr(v) if len(repr(v)) < 20 else f"len-{len(str(v))}",
)
def test_place_query_bounds(q: str, valid: bool) -> None:
    serializer = PlaceSearchQuerySerializer(data={"q": q})

    assert serializer.is_valid() is valid


def test_place_query_is_trimmed() -> None:
    serializer = PlaceSearchQuerySerializer(data={"q": "  Dallas, TX  "})

    assert serializer.is_valid()
    assert serializer.validated_data == {"q": "Dallas, TX"}


def test_place_query_is_required() -> None:
    serializer = PlaceSearchQuerySerializer(data={})

    assert not serializer.is_valid()
    assert flatten_errors(serializer.errors) == {"q": ["This field is required."]}


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-12-14T13:00:32.289631Z", datetime(2026, 12, 14, 13, 0, 32, tzinfo=UTC)),
        ("2026-12-14T13:00:32.999999Z", datetime(2026, 12, 14, 13, 0, 32, tzinfo=UTC)),
        ("2026-12-14T07:00:32.5-06:00", datetime(2026, 12, 14, 13, 0, 32, tzinfo=UTC)),
    ],
    ids=["microseconds", "just-under-a-second", "offset-and-half-a-second"],
)
def test_departure_is_read_to_the_second(value: str, expected: datetime) -> None:
    serializer = RoutePlanRequestSerializer(
        data=plan_body(departure_time=value), context={"now": NOW}
    )

    assert serializer.is_valid(), serializer.errors
    assert serializer.validated_data["departure_time"] == expected
    assert serializer.validated_data["departure_time"].microsecond == 0


# "Now" with a fraction of a second; bounds are compared to the second on both sides.
NOW_WITH_FRACTION = NOW + timedelta(microseconds=700_000)


@pytest.mark.parametrize(
    ("offset", "valid"),
    [
        (timedelta(minutes=-15, microseconds=900_000), True),
        (timedelta(minutes=-15), True),
        (timedelta(minutes=-15, seconds=-1, microseconds=900_000), False),
        (timedelta(days=14, microseconds=900_000), True),
        (timedelta(days=14, seconds=1), False),
    ],
    ids=[
        "15min-past-plus-fraction",
        "15min-past",
        "15min1s-past-plus-fraction",
        "14d-plus-fraction",
        "14d1s",
    ],
)
def test_departure_bounds_hold_at_their_edges_with_fractions(
    offset: timedelta, valid: bool
) -> None:
    serializer = RoutePlanRequestSerializer(
        data=plan_body(departure_time=(NOW + offset).isoformat()),
        context={"now": NOW_WITH_FRACTION},
    )

    assert serializer.is_valid() is valid
