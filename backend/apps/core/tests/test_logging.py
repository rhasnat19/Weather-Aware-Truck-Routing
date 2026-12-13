import io
import logging
import sys
from collections.abc import Iterator

import pytest
from pytest_django import Settings

from apps.core.logging import REDACTED, RedactingFormatter, redact_secrets

SENTINEL = "sentinel-key-do-not-log"


@pytest.fixture
def console() -> Iterator[io.StringIO]:
    """The root handler built from settings.LOGGING, writing to a buffer for the test."""
    handlers = [
        h
        for h in logging.getLogger().handlers
        if isinstance(h, logging.StreamHandler) and isinstance(h.formatter, RedactingFormatter)
    ]
    assert len(handlers) == 1, "settings.LOGGING should give the root one redacting console handler"
    stream = io.StringIO()
    previous = handlers[0].setStream(stream)
    yield stream
    handlers[0].setStream(previous)


def _raise_chained() -> None:
    try:
        raise ConnectionError(f"GET https://api.tomtom.com/search/2/search/x.json?key={SENTINEL}")
    except ConnectionError as err:
        raise RuntimeError(f"wrapped while holding {SENTINEL}") from err


@pytest.mark.parametrize("debug", [False, True], ids=["debug-off", "debug-on"])
def test_exception_text_cause_and_arguments_are_redacted(
    settings: Settings, console: io.StringIO, debug: bool
) -> None:
    settings.DEBUG = debug
    settings.TOMTOM_API_KEY = SENTINEL

    try:
        _raise_chained()
    except RuntimeError:
        logging.getLogger("apps.routing.providers").exception("failed with %s", SENTINEL)

    output = console.getvalue()
    assert SENTINEL not in output
    assert output.count(REDACTED) >= 3
    assert "The above exception was the direct cause" in output
    assert "ConnectionError" in output


@pytest.mark.parametrize("debug", [False, True], ids=["debug-off", "debug-on"])
def test_django_request_errors_go_only_through_the_redacting_handler(
    settings: Settings, console: io.StringIO, debug: bool
) -> None:
    settings.DEBUG = debug
    settings.TOMTOM_API_KEY = SENTINEL

    try:
        _raise_chained()
    except RuntimeError:
        logging.getLogger("django.request").error("Internal Server Error: /api/v1/", exc_info=True)

    assert logging.getLogger("django").handlers == []
    assert logging.getLogger("django.request").handlers == []
    assert SENTINEL not in console.getvalue()
    assert "Internal Server Error" in console.getvalue()


def test_cached_exception_text_is_redacted_for_other_handlers(settings: Settings) -> None:
    settings.TOMTOM_API_KEY = SENTINEL
    try:
        _raise_chained()
    except RuntimeError:
        record = logging.LogRecord("x", logging.ERROR, __file__, 1, "boom", None, None)
        record.exc_info = sys.exc_info()

    RedactingFormatter().format(record)

    assert record.exc_text is not None
    assert SENTINEL not in record.exc_text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("https://h/p?key=abc-other-key&x=1", f"https://h/p?key={REDACTED}&x=1"),
        ("https://h/p?a=1&KEY=abc123", f"https://h/p?a=1&KEY={REDACTED}"),
        ("https://h/p?api_key=abc123 done", f"https://h/p?api_key={REDACTED} done"),
        ("monkey=banana and key = value", "monkey=banana and key = value"),
    ],
    ids=["other-key", "upper-case", "api-key", "not-a-query-parameter"],
)
def test_any_key_query_parameter_is_redacted(settings: Settings, text: str, expected: str) -> None:
    settings.TOMTOM_API_KEY = ""

    assert redact_secrets(text) == expected


def test_configured_key_is_redacted_anywhere(settings: Settings) -> None:
    settings.TOMTOM_API_KEY = SENTINEL

    assert (
        redact_secrets(f"token {SENTINEL}, again {SENTINEL}")
        == f"token {REDACTED}, again {REDACTED}"
    )


def test_empty_key_changes_nothing_else(settings: Settings) -> None:
    settings.TOMTOM_API_KEY = ""

    assert (
        redact_secrets("provider=tomtom op=route outcome=200")
        == "provider=tomtom op=route outcome=200"
    )
