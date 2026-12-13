"""The real provider adapters, each built on first use and shared by the process."""

import functools

from apps.routing.providers.base import (
    PlaceSearchProvider,
    RoutingProvider,
    TownIndex,
    WeatherProvider,
)
from apps.routing.providers.geonames_towns import default_town_index
from apps.routing.providers.open_meteo import OpenMeteoForecast
from apps.routing.providers.tomtom_routing import TomTomRouting
from apps.routing.providers.tomtom_search import TomTomPlaceSearch


@functools.cache
def routing_provider() -> RoutingProvider:
    return TomTomRouting()


@functools.cache
def place_search_provider() -> PlaceSearchProvider:
    return TomTomPlaceSearch()


@functools.cache
def weather_provider() -> WeatherProvider:
    return OpenMeteoForecast()


def town_index() -> TownIndex:
    return default_town_index()
