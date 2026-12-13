import math

import pytest

from apps.routing.domain.geometry import EARTH_RADIUS_MILES, LatLon, haversine_miles

ONE_DEGREE_OF_ARC_MILES = math.pi * EARTH_RADIUS_MILES / 180


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        (LatLon(40.0, -88.0), LatLon(40.0, -88.0), 0.0),
        (LatLon(0.0, 0.0), LatLon(1.0, 0.0), ONE_DEGREE_OF_ARC_MILES),
        (LatLon(0.0, 0.0), LatLon(0.0, 1.0), ONE_DEGREE_OF_ARC_MILES),
        (LatLon(0.0, 179.5), LatLon(0.0, -179.5), ONE_DEGREE_OF_ARC_MILES),
        (
            LatLon(60.0, 0.0),
            LatLon(60.0, 1.0),
            2
            * EARTH_RADIUS_MILES
            * math.asin(math.cos(math.radians(60)) * math.sin(math.radians(0.5))),
        ),
        (LatLon(0.0, 0.0), LatLon(0.0, 180.0), math.pi * EARTH_RADIUS_MILES),
        (LatLon(90.0, 0.0), LatLon(-90.0, 0.0), math.pi * EARTH_RADIUS_MILES),
    ],
    ids=[
        "same-point",
        "one-degree-meridian",
        "one-degree-equator",
        "antimeridian",
        "60N",
        "antipodal",
        "pole-to-pole",
    ],
)
def test_haversine_miles_matches_great_circle_distance(
    a: LatLon, b: LatLon, expected: float
) -> None:
    assert haversine_miles(a, b) == pytest.approx(expected, abs=1e-9)


def test_haversine_miles_is_symmetric() -> None:
    chicago, st_louis = LatLon(41.87811, -87.6298), LatLon(38.62700, -90.19940)

    assert haversine_miles(chicago, st_louis) == haversine_miles(st_louis, chicago)


@pytest.mark.parametrize("miles", [0.99, 1.0, 1.01], ids=lambda m: f"{m}mi")
def test_haversine_miles_resolves_the_one_mile_trip_minimum(miles: float) -> None:
    origin = LatLon(40.0, -88.0)
    destination = LatLon(40.0 + miles / ONE_DEGREE_OF_ARC_MILES, -88.0)

    assert haversine_miles(origin, destination) == pytest.approx(miles, abs=1e-9)
