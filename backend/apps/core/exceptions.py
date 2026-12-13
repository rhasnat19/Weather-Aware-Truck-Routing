import logging
from collections.abc import Mapping
from typing import ClassVar

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import SuspiciousOperation
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.response import Response
from rest_framework.settings import api_settings
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger(__name__)

type ErrorFields = dict[str, list[str]]

# Fixed text per code: a message never carries exception text, provider replies or URLs.
ERROR_MESSAGES: Mapping[str, str] = {
    "validation_error": "Some fields need attention.",
    "throttled": "Too many requests. Wait a moment and try again.",
    "not_found": "Nothing exists at this address.",
    "method_not_allowed": "This address does not accept that method.",
    "parse_error": "The request body is not valid JSON.",
    "unsupported_media_type": "Send the request body as JSON (Content-Type: application/json).",
    "not_acceptable": "This API only responds with JSON.",
    "permission_denied": "You do not have permission to do that.",
    "bad_request": "The request could not be understood.",
    "server_error": "Something went wrong on our side. Try again in a minute.",
}
FALLBACK_MESSAGE = "The request could not be completed."


class ServiceError(Exception):
    """Base for plain-Python feature errors; the handler maps them by these attributes."""

    code: ClassVar[str] = "server_error"
    status_code: ClassVar[int] = status.HTTP_500_INTERNAL_SERVER_ERROR
    message: ClassVar[str] = ERROR_MESSAGES["server_error"]


def error_body(
    code: str, *, message: str | None = None, fields: ErrorFields | None = None
) -> dict[str, object]:
    return {
        "code": code,
        "message": message if message is not None else ERROR_MESSAGES.get(code, FALLBACK_MESSAGE),
        "fields": fields if fields is not None else {},
    }


def flatten_errors(detail: object, path: str = "") -> ErrorFields:
    """Turn DRF's nested error detail into {"dotted.path": [messages]}."""
    flat: ErrorFields = {}
    _flatten_into(flat, detail, path)
    return flat


def _flatten_into(flat: ErrorFields, detail: object, path: str) -> None:
    if isinstance(detail, Mapping):
        for key, value in detail.items():
            _flatten_into(flat, value, f"{path}.{key}" if path else str(key))
    elif isinstance(detail, list | tuple):
        for index, item in enumerate(detail):
            if isinstance(item, Mapping | list | tuple):
                _flatten_into(flat, item, f"{path}.{index}" if path else str(index))
            else:
                flat.setdefault(path or api_settings.NON_FIELD_ERRORS_KEY, []).append(str(item))
    else:
        flat.setdefault(path or api_settings.NON_FIELD_ERRORS_KEY, []).append(str(detail))


def _view_name(context: Mapping[str, object]) -> str:
    view = context.get("view")
    return type(view).__name__ if view is not None else "unknown view"


def exception_handler(exc: Exception, context: Mapping[str, object]) -> Response:
    """Shape every API failure as {code, message, fields}, in DEBUG too."""
    if isinstance(exc, ServiceError):
        if exc.status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
            logger.warning("%s (%s) in %s", exc.code, type(exc).__name__, _view_name(context))
        return Response(error_body(exc.code, message=exc.message), status=exc.status_code)

    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()
    elif isinstance(exc, SuspiciousOperation):
        logger.warning("suspicious request (%s) in %s", type(exc).__name__, _view_name(context))
        return Response(error_body("bad_request"), status=status.HTTP_400_BAD_REQUEST)

    if not isinstance(exc, exceptions.APIException):
        logger.exception("unhandled %s in %s", type(exc).__name__, _view_name(context))
        return Response(error_body("server_error"), status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    # DRF's handler keeps its headers (Retry-After on 429); only the body is replaced.
    response = drf_exception_handler(exc, dict(context)) or Response(status=exc.status_code)
    if isinstance(exc, exceptions.ValidationError):
        response.data = error_body("validation_error", fields=flatten_errors(exc.detail))
    elif isinstance(exc, exceptions.Throttled):
        response.data = error_body("throttled")
    else:
        codes = exc.get_codes()
        response.data = error_body(codes if isinstance(codes, str) else exc.default_code)
    if response.status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
        logger.error("%s (%s) in %s", exc.default_code, type(exc).__name__, _view_name(context))
    return response
