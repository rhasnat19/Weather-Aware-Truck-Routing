import logging

import pytest
from django.core.exceptions import DisallowedHost
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions

from apps.core.exceptions import ERROR_MESSAGES, ServiceError, exception_handler, flatten_errors

SECRET_DETAIL = "sentinel-key-do-not-log https://provider.example/route?key=sentinel-key-do-not-log"


class _OutageError(ServiceError):
    code = "example_outage"
    status_code = 503
    message = "Example outage message."


class _RefusedError(ServiceError):
    code = "example_refused"
    status_code = 400
    message = "Example refusal message."


SERVICE_MESSAGES = {_OutageError.message, _RefusedError.message}


@pytest.mark.parametrize(
    ("exc", "status", "code"),
    [
        (exceptions.NotFound(), 404, "not_found"),
        (Http404(SECRET_DETAIL), 404, "not_found"),
        (exceptions.MethodNotAllowed("DELETE"), 405, "method_not_allowed"),
        (exceptions.ParseError(SECRET_DETAIL), 400, "parse_error"),
        (exceptions.UnsupportedMediaType("text/plain"), 415, "unsupported_media_type"),
        (exceptions.NotAcceptable(), 406, "not_acceptable"),
        (exceptions.PermissionDenied(SECRET_DETAIL), 403, "permission_denied"),
        (DjangoPermissionDenied(SECRET_DETAIL), 403, "permission_denied"),
        (DisallowedHost(SECRET_DETAIL), 400, "bad_request"),
        (exceptions.Throttled(wait=7), 429, "throttled"),
        (_RefusedError(SECRET_DETAIL), 400, "example_refused"),
        (_OutageError(SECRET_DETAIL), 503, "example_outage"),
        (RuntimeError(SECRET_DETAIL), 500, "server_error"),
        (ValueError(SECRET_DETAIL), 500, "server_error"),
    ],
    ids=lambda value: type(value).__name__ if isinstance(value, Exception) else str(value),
)
def test_every_failure_gets_the_envelope(exc: Exception, status: int, code: str) -> None:
    response = exception_handler(exc, {"view": None})

    assert response.status_code == status
    assert set(response.data) == {"code", "message", "fields"}
    assert response.data["code"] == code
    assert response.data["message"] in {*ERROR_MESSAGES.values(), *SERVICE_MESSAGES}
    assert response.data["fields"] == {}
    assert SECRET_DETAIL not in str(response.data)


@pytest.mark.parametrize(
    ("exc", "message"),
    [
        (exceptions.MethodNotAllowed("DELETE"), ERROR_MESSAGES["method_not_allowed"]),
        (
            exceptions.ParseError("JSON parse error - Expecting value"),
            ERROR_MESSAGES["parse_error"],
        ),
        (RuntimeError("boom"), ERROR_MESSAGES["server_error"]),
        (_OutageError("internal detail"), _OutageError.message),
    ],
    ids=["drf-detail-replaced", "parser-text-replaced", "unexpected", "service-error"],
)
def test_message_is_fixed_text_for_the_code(exc: Exception, message: str) -> None:
    response = exception_handler(exc, {"view": None})

    assert response.data["message"] == message


def test_unknown_drf_code_gets_a_generic_message() -> None:
    response = exception_handler(exceptions.APIException("internal detail"), {"view": None})

    assert response.status_code == 500
    assert response.data == {
        "code": "error",
        "message": "The request could not be completed.",
        "fields": {},
    }


def test_throttled_keeps_retry_after_header() -> None:
    response = exception_handler(exceptions.Throttled(wait=7), {"view": None})

    assert response["Retry-After"] == "7"


def test_validation_error_flattens_nested_fields() -> None:
    exc = exceptions.ValidationError(
        {"origin": {"lat": ["Too big."]}, "non_field_errors": ["Too close."]}
    )

    response = exception_handler(exc, {"view": None})

    assert response.status_code == 400
    assert response.data == {
        "code": "validation_error",
        "message": "Some fields need attention.",
        "fields": {"origin.lat": ["Too big."], "non_field_errors": ["Too close."]},
    }


@pytest.mark.parametrize(
    ("detail", "expected"),
    [
        ({"q": ["Required."]}, {"q": ["Required."]}),
        ({"origin": {"lat": ["A", "B"]}}, {"origin.lat": ["A", "B"]}),
        ({"origin": {"non_field_errors": ["X"]}}, {"origin.non_field_errors": ["X"]}),
        ({"stops": [{}, {"lat": ["Bad."]}]}, {"stops.1.lat": ["Bad."]}),
        ({"levels": {"3": ["Bad."]}}, {"levels.3": ["Bad."]}),
        (["Top level."], {"non_field_errors": ["Top level."]}),
        ("Plain.", {"non_field_errors": ["Plain."]}),
        ({"a": {"b": {"c": ["Deep."]}}}, {"a.b.c": ["Deep."]}),
    ],
    ids=[
        "flat",
        "nested",
        "nested-non-field",
        "list-item",
        "list-field-index",
        "list",
        "str",
        "deep",
    ],
)
def test_flatten_errors_uses_dotted_paths(detail: object, expected: dict[str, list[str]]) -> None:
    assert flatten_errors(detail) == expected


def test_unexpected_error_is_logged_with_traceback(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.ERROR, logger="apps.core.exceptions"):
        exception_handler(RuntimeError("boom"), {"view": None})

    records = [r for r in caplog.records if r.name == "apps.core.exceptions"]
    assert len(records) == 1
    assert records[0].exc_info is not None


def test_service_error_log_line_omits_its_detail(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG, logger="apps.core.exceptions"):
        exception_handler(_OutageError(SECRET_DETAIL), {"view": None})

    assert "example_outage" in caplog.text
    assert SECRET_DETAIL not in caplog.text
