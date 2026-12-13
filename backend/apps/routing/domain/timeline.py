from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from apps.routing.domain.checkpoints import CheckpointSite, forecast_step, span_boundaries
from apps.routing.domain.geometry import LatLon, RouteLine
from apps.routing.domain.plan import SLIDER_HOURS

SECONDS_PER_HOUR = 3600


@dataclass(frozen=True, slots=True)
class TruckPosition:
    """Where the truck is a whole number of hours after departure."""

    hour: int
    mile: float
    point: LatLon
    arrived: bool
    checkpoint_index: int


def slider_steps(departure: datetime) -> tuple[datetime, ...]:
    """The forecast step for each slider hour 0-48, aligned as checkpoints are."""
    if departure.utcoffset() is None:
        raise ValueError("departure must be timezone-aware")
    # In UTC, so an hour is 3,600 seconds across a clock change.
    start = departure.astimezone(UTC)
    return tuple(forecast_step(start + timedelta(hours=hour)) for hour in range(SLIDER_HOURS))


def truck_positions(
    line: RouteLine, *, checkpoints: Sequence[CheckpointSite]
) -> tuple[TruckPosition, ...]:
    """The truck each slider hour by the provider's times, and the checkpoint span it is in."""
    if not checkpoints:
        raise ValueError("truck positions need the route's checkpoints")
    boundaries = span_boundaries(checkpoints)
    last = len(checkpoints) - 1
    positions: list[TruckPosition] = []
    for hour in range(SLIDER_HOURS):
        seconds = hour * SECONDS_PER_HOUR
        if seconds >= line.travel_time_s:
            positions.append(
                TruckPosition(
                    hour, line.length_miles, line.points[-1], arrived=True, checkpoint_index=last
                )
            )
            continue
        mile = line.mile_at(seconds)
        positions.append(
            TruckPosition(
                hour,
                mile,
                line.point_at(mile),
                arrived=False,
                checkpoint_index=bisect_right(boundaries, mile),
            )
        )
    return tuple(positions)
