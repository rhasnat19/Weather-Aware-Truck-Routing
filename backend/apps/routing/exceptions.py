from apps.core.exceptions import ServiceError


class NoRouteFoundError(ServiceError):
    code = "no_route_found"
    status_code = 400
    message = "No truck route was found between these two places. Try places on or near a road."


class TripTooLongError(ServiceError):
    code = "trip_too_long"
    status_code = 400
    message = (
        "This trip needs too many weather lookups. Choose a wider checkpoint interval "
        "(25 or 50 miles), or plan a shorter trip."
    )


class ProviderBadResponseError(ServiceError):
    code = "provider_bad_response"
    status_code = 502
    message = "A data provider sent a reply we could not read. Try again in a minute."


class ProviderPayloadError(ProviderBadResponseError):
    """A provider reply that does not match its documented shape; `path` names the field."""

    def __init__(self, path: str) -> None:
        super().__init__(f"unexpected reply at {path}")
        self.path = path


class ProviderUnavailableError(ServiceError):
    code = "provider_unavailable"
    status_code = 503
    message = "Routing or weather data is unavailable right now. Try again in a minute."


class ProviderTimeoutError(ProviderUnavailableError):
    """No answer within the read timeout or the call's limit; a 503 unless the caller knows more."""


class RoutingTimeoutError(ServiceError):
    code = "routing_timeout"
    status_code = 504
    message = (
        "The routes for this trip took too long to work out. A shorter trip, or a nearby start "
        "or end point, may work."
    )
