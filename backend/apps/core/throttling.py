from rest_framework.throttling import ScopedRateThrottle


class DailyScopedRateThrottle(ScopedRateThrottle):
    """A second count per client, for views that set `daily_throttle_scope`."""

    scope_attr = "daily_throttle_scope"
