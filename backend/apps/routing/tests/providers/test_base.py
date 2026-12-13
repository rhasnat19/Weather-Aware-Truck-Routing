from datetime import UTC, datetime, timedelta, timezone

import pytest

from apps.routing.domain.geometry import LatLon
from apps.routing.providers.base import (
    HourlyForecast,
    PlaceSearchProvider,
    ProviderRoute,
    RoutingProvider,
    TownIndex,
    WeatherProvider,
)
from apps.routing.providers.geonames_towns import GeoNamesTownIndex
from apps.routing.providers.open_meteo import OpenMeteoForecast
from apps.routing.providers.tomtom_routing import TomTomRouting
from apps.routing.providers.tomtom_search import TomTomPlaceSearch

A, B, C = LatLon(32.7, -96.8), LatLon(32.8, -96.8), LatLon(32.9, -96.8)
START = datetime(2030, 1, 15, 15, 0, tzinfo=UTC)


def test_adapters_satisfy_their_protocols() -> None:
    # mypy checks these assignments against the Protocols; building them makes no request.
    routing: RoutingProvider = TomTomRouting()
    search: PlaceSearchProvider = TomTomPlaceSearch()
    weather: WeatherProvider = OpenMeteoForecast()
    towns: TownIndex = GeoNamesTownIndex([])

    assert weather.max_places_per_request == 100
    assert {type(p).__name__ for p in (routing, search, towns)} == {
        "TomTomRouting",
        "TomTomPlaceSearch",
        "GeoNamesTownIndex",
    }


def test_a_valid_route_keeps_its_values() -> None:
    route = ProviderRoute(
        points=(A, B, C), point_times_s=(0, 60, 60), distance_miles=13.8, travel_time_s=60
    )

    assert route.point_times_s == (0, 60, 60)


@pytest.mark.parametrize(
    ("points", "times", "miles", "seconds", "message"),
    [
        ((A,), (0,), 1.0, 1.0, "two or more points"),
        ((A, B), (0,), 1.0, 1.0, "each with a time"),
        ((A, B), (5, 10), 1.0, 1.0, "start at 0"),
        ((A, B, C), (0, 10, 9), 1.0, 1.0, "never decrease"),
        ((A, B), (0, 10), float("nan"), 1.0, "finite"),
        ((A, B), (0, 10), 1.0, -1.0, "not negative"),
    ],
    ids=[
        "one-point",
        "missing-time",
        "first-not-zero",
        "decreasing",
        "nan-distance",
        "negative-time",
    ],
)
def test_invalid_routes_are_refused(
    points: tuple[LatLon, ...], times: tuple[float, ...], miles: float, seconds: float, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        ProviderRoute(
            points=points, point_times_s=times, distance_miles=miles, travel_time_s=seconds
        )


def test_a_valid_forecast_reports_its_hours() -> None:
    values = (1.0, None, 2.0)

    forecast = HourlyForecast(
        start=START, wind_mph=values, gust_mph=values, rain_in_hr=values, snow_in_hr=values
    )

    assert forecast.hours == 3


@pytest.mark.parametrize(
    "start",
    [
        datetime(2030, 1, 15, 15, 0),
        START.astimezone(timezone(timedelta(hours=-6))),
        START.replace(minute=30),
    ],
    ids=["naive", "not-utc", "off-the-hour"],
)
def test_forecast_start_must_be_utc_on_the_hour(start: datetime) -> None:
    with pytest.raises(ValueError, match="UTC time on the hour"):
        HourlyForecast(
            start=start, wind_mph=(1.0,), gust_mph=(1.0,), rain_in_hr=(0.0,), snow_in_hr=(0.0,)
        )


def test_forecast_series_must_share_one_length() -> None:
    with pytest.raises(ValueError, match="same length"):
        HourlyForecast(
            start=START, wind_mph=(1.0, 2.0), gust_mph=(1.0,), rain_in_hr=(0.0,), snow_in_hr=(0.0,)
        )
