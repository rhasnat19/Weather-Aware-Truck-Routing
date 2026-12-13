# Docs, checked 2026-12-13: https://docs.tomtom.com/routing-api/documentation/tomtom-maps/v1/calculate-route
"""TomTom Calculate Route in truck mode; results are never cached or stored (terms, clause 11.4)."""

import logging
import math
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from itertools import pairwise

import httpx
from django.utils import timezone

from apps.routing.domain.geometry import LatLon, haversine_miles
from apps.routing.exceptions import (
    NoRouteFoundError,
    ProviderBadResponseError,
    ProviderPayloadError,
    ProviderUnavailableError,
)
from apps.routing.providers.base import ProviderRoute
from apps.routing.providers.http import (
    MAX_CALL_S,
    QueryParams,
    Reply,
    Sleep,
    fetch_json,
    is_unavailable_status,
    log_bad_reply,
)
from apps.routing.providers.payload import int_at, list_at, mapping_at, number_at
from apps.routing.providers.tomtom import TOMTOM_HOST, tomtom_client, tomtom_key_configured

logger = logging.getLogger(__name__)

PROVIDER = "tomtom"
OPERATION = "route"
ROUTE_URL_PREFIX = f"https://{TOMTOM_HOST}/routing/1/calculateRoute/"
ROUTE_URL_SUFFIX = "/json"

METERS_PER_MILE = 1609.344
KG_PER_LB = 0.45359237
CM_PER_INCH = 2.54
MAX_ALTERNATIVES = 5
# Decoded bytes; three 100,000-point routes with a time at every point measure 26 MiB.
MAX_REPLY_BYTES = 32 * 1024 * 1024
DEPART_NOW_MARGIN = timedelta(minutes=1)
# A circle waypoint adds no leg and needs no exact road match; the docs cap the radius at 135 km.
VIA_RADIUS_M = 10_000
# Truck dimensions sent to the router, in inches: 13 ft 6 in high, 8 ft 6 in wide, 73 ft long.
TRUCK_HEIGHT_IN = 162
TRUCK_WIDTH_IN = 102
TRUCK_LENGTH_IN = 876
# Sanity bounds on reply values: about 25,000 miles and 30 days.
MAX_ROUTE_M = 40_000_000.0
MAX_TRAVEL_S = 30 * 86_400.0

NO_ROUTE_CODES = frozenset({"NO_ROUTE_FOUND", "MAP_MATCHING_FAILURE"})
KNOWN_ERROR_CODES = NO_ROUTE_CODES | {
    "BAD_INPUT",
    "COMPUTE_TIME_LIMIT_EXCEEDED",
    "CANNOT_RESTORE_BASEROUTE",
    "NO_RANGE_FOUND",
}


class TomTomRouting:
    def __init__(
        self,
        *,
        transport: httpx.BaseTransport | None = None,
        sleep: Sleep = time.sleep,
        clock: Callable[[], datetime] = timezone.now,
    ) -> None:
        self._client = tomtom_client(transport)
        self._sleep = sleep
        self._clock = clock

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
        _check_request(origin, destination, via, departure, gross_weight_lb, alternatives)
        if not tomtom_key_configured():
            logger.warning("provider=%s op=%s outcome=no_key", PROVIDER, OPERATION)
            raise ProviderUnavailableError("tomtom route: no key configured")
        url = ROUTE_URL_PREFIX + route_locations(origin, destination, via) + ROUTE_URL_SUFFIX
        params = route_params(
            departure=departure,
            now=self._clock(),
            gross_weight_lb=gross_weight_lb,
            alternatives=alternatives,
        )
        reply = fetch_json(
            self._client.get(),
            url,
            params=params,
            provider=PROVIDER,
            operation=OPERATION,
            sleep=self._sleep,
            max_bytes=MAX_REPLY_BYTES,
            # TomTom can take over 10 s to compute alternatives for a long trip.
            read_timeout_s=MAX_CALL_S,
        )
        return _routes_from_reply(reply)


def route_locations(origin: LatLon, destination: LatLon, via: LatLon | None) -> str:
    stops = [_location(origin)]
    if via is not None:
        stops.append(f"circle({_location(via)},{VIA_RADIUS_M})")
    stops.append(_location(destination))
    return ":".join(stops)


def route_params(
    *, departure: datetime, now: datetime, gross_weight_lb: int, alternatives: int
) -> QueryParams:
    when = departure.astimezone(UTC).replace(microsecond=0)
    starts_now = when <= now + DEPART_NOW_MARGIN
    return {
        "travelMode": "truck",
        "vehicleCommercial": "true",
        "vehicleWeight": str(math.ceil(gross_weight_lb * KG_PER_LB)),
        "vehicleHeight": _meters(TRUCK_HEIGHT_IN),
        "vehicleWidth": _meters(TRUCK_WIDTH_IN),
        "vehicleLength": _meters(TRUCK_LENGTH_IN),
        "routeType": "fastest",
        "traffic": "true",
        # "now" is documented; a timestamp this close could be in the past when it arrives.
        "departAt": "now" if starts_now else when.isoformat(),
        "maxAlternatives": str(alternatives),
        "routeRepresentation": "polyline",
        "extendedRouteRepresentation": "travelTime",
    }


def parse_routes(body: object) -> tuple[ProviderRoute, ...]:
    routes = list_at(mapping_at(body, "body").get("routes"), "routes", min_length=1)
    return tuple(_parse_route(route, f"routes[{i}]") for i, route in enumerate(routes))


def _routes_from_reply(reply: Reply) -> tuple[ProviderRoute, ...]:
    if reply.status == 200:
        try:
            return parse_routes(reply.body)
        except ProviderPayloadError as err:
            log_bad_reply(PROVIDER, OPERATION, err.path)
            raise
    code = _known_error_code(reply.body)
    if reply.status == 400 and code in NO_ROUTE_CODES:
        logger.info("provider=%s op=%s outcome=no_route code=%s", PROVIDER, OPERATION, code)
        raise NoRouteFoundError(f"tomtom route: {code}")
    if is_unavailable_status(reply.status):
        raise ProviderUnavailableError(f"tomtom route: status {reply.status}")
    log_bad_reply(PROVIDER, OPERATION, f"status {reply.status} code {code or 'unknown'}")
    raise ProviderBadResponseError(f"tomtom route: status {reply.status}")


def _known_error_code(body: object) -> str:
    """The documented error code, or "" (the message carries coordinates, so it is never read)."""
    if not isinstance(body, dict):
        return ""
    detail = body.get("detailedError")
    code = detail.get("code") if isinstance(detail, dict) else None
    return code if isinstance(code, str) and code in KNOWN_ERROR_CODES else ""


def _parse_route(value: object, path: str) -> ProviderRoute:
    route = mapping_at(value, path)
    summary = mapping_at(route.get("summary"), f"{path}.summary")
    length_m = number_at(
        summary.get("lengthInMeters"),
        f"{path}.summary.lengthInMeters",
        minimum=0,
        maximum=MAX_ROUTE_M,
    )
    travel_s = number_at(
        summary.get("travelTimeInSeconds"),
        f"{path}.summary.travelTimeInSeconds",
        minimum=0,
        maximum=MAX_TRAVEL_S,
    )
    raw, joints = _leg_points(route.get("legs"), f"{path}.legs")
    anchors = _progress(route.get("progress"), f"{path}.progress")

    # Joint convention is undocumented; the last progress entry (the last point) tells which.
    last = anchors[-1][0]
    deduped = [p for i, p in enumerate(raw) if i not in joints]
    if last == len(raw) - 1:
        raw_times = _interpolate(raw, anchors, f"{path}.progress")
        times = [t for i, t in enumerate(raw_times) if i not in joints]
    elif joints and last == len(deduped) - 1:
        times = _interpolate(deduped, anchors, f"{path}.progress")
    else:
        raise ProviderPayloadError(f"{path}.progress")
    if len(deduped) < 2:
        raise ProviderPayloadError(f"{path}.legs")
    try:
        built: ProviderRoute | None = ProviderRoute(
            points=tuple(deduped),
            point_times_s=tuple(times),
            distance_miles=length_m / METERS_PER_MILE,
            travel_time_s=travel_s,
        )
    except ValueError:
        built = None
    if built is None:
        raise ProviderPayloadError(path)
    return built


def _leg_points(value: object, path: str) -> tuple[list[LatLon], frozenset[int]]:
    """All legs' points in order, plus the raw indices that repeat the previous leg's last point."""
    points: list[LatLon] = []
    joints: set[int] = set()
    for leg_index, leg_value in enumerate(list_at(value, path, min_length=1)):
        leg_path = f"{path}[{leg_index}]"
        leg = mapping_at(leg_value, leg_path)
        leg_points = list_at(leg.get("points"), f"{leg_path}.points", min_length=1)
        for point_index, point_value in enumerate(leg_points):
            point = _point(point_value, f"{leg_path}.points[{point_index}]")
            if point_index == 0 and points and point == points[-1]:
                joints.add(len(points))
            points.append(point)
    return points, frozenset(joints)


def _point(value: object, path: str) -> LatLon:
    point = mapping_at(value, path)
    lat = number_at(point.get("latitude"), f"{path}.latitude", minimum=-90, maximum=90)
    lon = number_at(point.get("longitude"), f"{path}.longitude", minimum=-180, maximum=180)
    return LatLon(lat, lon)


def _progress(value: object, path: str) -> list[tuple[int, float]]:
    anchors: list[tuple[int, float]] = []
    for k, entry_value in enumerate(list_at(value, path, min_length=2)):
        entry = mapping_at(entry_value, f"{path}[{k}]")
        index = int_at(entry.get("pointIndex"), f"{path}[{k}].pointIndex", minimum=0)
        seconds = number_at(
            entry.get("travelTimeInSeconds"),
            f"{path}[{k}].travelTimeInSeconds",
            minimum=0,
            maximum=MAX_TRAVEL_S,
        )
        anchors.append((index, seconds))
    if anchors[0] != (0, 0.0) or any(b[0] <= a[0] or b[1] < a[1] for a, b in pairwise(anchors)):
        raise ProviderPayloadError(path)
    return anchors


def _interpolate(
    points: Sequence[LatLon], anchors: Sequence[tuple[int, float]], path: str
) -> list[float]:
    """Times at every point, linear in haversine distance between progress entries."""
    if anchors[-1][0] != len(points) - 1:
        raise ProviderPayloadError(path)
    times = [0.0] * len(points)
    for (i0, t0), (i1, t1) in pairwise(anchors):
        steps = [haversine_miles(points[k], points[k + 1]) for k in range(i0, i1)]
        total = sum(steps)
        run = 0.0
        times[i0] = t0
        for k in range(i0 + 1, i1):
            run += steps[k - i0 - 1]
            share = run / total if total > 0 else (k - i0) / (i1 - i0)
            times[k] = min(t1, t0 + (t1 - t0) * share)
        times[i1] = t1
    return times


def _check_request(
    origin: LatLon,
    destination: LatLon,
    via: LatLon | None,
    departure: datetime,
    gross_weight_lb: int,
    alternatives: int,
) -> None:
    for point in (origin, destination, *([via] if via is not None else [])):
        if not (-90 <= point.lat <= 90 and -180 <= point.lon <= 180):
            raise ValueError("coordinates must be finite and in range")
    if departure.utcoffset() is None:
        raise ValueError("departure must be timezone-aware")
    if isinstance(gross_weight_lb, bool) or gross_weight_lb <= 0:
        raise ValueError("gross weight must be a positive number of pounds")
    if not 0 <= alternatives <= MAX_ALTERNATIVES:
        raise ValueError("alternatives must be between 0 and 5")


def _location(point: LatLon) -> str:
    return f"{point.lat:.6f},{point.lon:.6f}"


def _meters(inches: int) -> str:
    # Rounded up to the centimetre, so a clearance check never sees a smaller truck.
    return f"{math.ceil(inches * CM_PER_INCH) / 100:.2f}"
