from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import pairwise

from apps.routing.domain.geometry import LatLon, RouteLine

# An interval mark closer than this to the destination is float noise, not a checkpoint.
END_TOLERANCE_MILES = 1e-6


@dataclass(frozen=True, slots=True)
class CheckpointSite:
    """Where and when the truck reaches a checkpoint, and the stretch of route it stands for."""

    mile: float
    point: LatLon
    drive_time_s: float
    eta: datetime
    span_start_mile: float
    span_end_mile: float


def checkpoint_miles(length_miles: float, interval_miles: float) -> tuple[float, ...]:
    """Mile 0, every interval, and the destination, which replaces a mark at the very end."""
    if length_miles <= 0 or interval_miles <= 0:
        raise ValueError("route length and interval must be positive")
    miles = [0.0]
    k = 1
    while k * interval_miles < length_miles - END_TOLERANCE_MILES:
        miles.append(float(k * interval_miles))
        k += 1
    miles.append(length_miles)
    return tuple(miles)


def plan_checkpoints(
    line: RouteLine, *, interval_miles: float, departure: datetime
) -> tuple[CheckpointSite, ...]:
    """Checkpoints with whole-second ETAs from the provider's times, spans halfway to neighbours."""
    if departure.utcoffset() is None:
        raise ValueError("departure must be timezone-aware")
    start_utc = departure.astimezone(UTC)
    miles = checkpoint_miles(line.length_miles, interval_miles)
    boundaries = [(a + b) / 2 for a, b in pairwise(miles)]
    starts = (0.0, *boundaries)
    ends = (*boundaries, line.length_miles)
    sites: list[CheckpointSite] = []
    for mile, start, end in zip(miles, starts, ends, strict=True):
        # Whole seconds, so the reported ETA and the forecast step read from it agree.
        seconds = float(round(line.time_at(mile)))
        sites.append(
            CheckpointSite(
                mile=mile,
                point=line.point_at(mile),
                drive_time_s=seconds,
                eta=start_utc + timedelta(seconds=seconds),
                span_start_mile=start,
                span_end_mile=end,
            )
        )
    return tuple(sites)


def span_boundaries(checkpoints: Sequence[CheckpointSite]) -> tuple[float, ...]:
    """The miles where one checkpoint's span ends and the next one's begins."""
    return tuple(site.span_end_mile for site in checkpoints[:-1])


def forecast_step(moment: datetime) -> datetime:
    """Step at the end of the hour holding moment, in UTC: 14:30 reads 15:00, 14:00 reads 14:00."""
    if moment.utcoffset() is None:
        raise ValueError("moment must be timezone-aware")
    utc = moment.astimezone(UTC)
    hour = utc.replace(minute=0, second=0, microsecond=0)
    return hour if hour == utc else hour + timedelta(hours=1)
