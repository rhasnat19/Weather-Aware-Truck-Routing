import logging
from collections.abc import Callable

from django.core.exceptions import BadRequest, PermissionDenied, SuspiciousOperation
from django.http import Http404, HttpRequest, JsonResponse
from django.http.response import HttpResponseBase

from apps.core.exceptions import error_body

logger = logging.getLogger(__name__)

# Django answers these itself, through the project's 400, 403 and 404 handlers.
ANSWERED_BY_DJANGO = (Http404, PermissionDenied, SuspiciousOperation, BadRequest)


def is_api_path(path: str) -> bool:
    return path == "/api" or path.startswith("/api/")


class ApiServerErrorMiddleware:
    """The JSON 500 envelope when an API response fails after its view, in DEBUG too."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponseBase]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponseBase:
        return self.get_response(request)

    def process_exception(self, request: HttpRequest, exception: Exception) -> JsonResponse | None:
        if not is_api_path(request.path_info) or isinstance(exception, ANSWERED_BY_DJANGO):
            return None
        logger.error(
            "unhandled %s answering %r",
            type(exception).__name__,
            request.path_info,
            exc_info=exception,
        )
        return JsonResponse(error_body("server_error"), status=500)
