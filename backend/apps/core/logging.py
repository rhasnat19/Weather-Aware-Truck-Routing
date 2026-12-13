"""Log formatting that masks provider keys; imported by the logging config, before apps load."""

import logging
import re
from types import TracebackType
from typing import override
from urllib.parse import quote

from django.conf import settings

type ExcInfo = (
    tuple[type[BaseException], BaseException, TracebackType | None] | tuple[None, None, None]
)

REDACTED = "[redacted]"
# Any key= query value, so a keyed URL is masked even if the configured key has changed.
KEY_PARAM = re.compile(r"([?&](?:api_?)?key=)[^&#\s\"'<>]+", re.IGNORECASE)


def redact_secrets(text: str) -> str:
    key = settings.TOMTOM_API_KEY if settings.configured else ""
    if key:
        for form in {key, quote(key, safe="")}:
            text = text.replace(form, REDACTED)
    return KEY_PARAM.sub(rf"\g<1>{REDACTED}", text)


class RedactingFormatter(logging.Formatter):
    """Masks keys in the fully formatted record: message, arguments, exception and stack."""

    @override
    def format(self, record: logging.LogRecord) -> str:
        return redact_secrets(super().format(record))

    @override
    def formatException(self, ei: ExcInfo) -> str:
        # Cached on the record as exc_text, which other handlers' formatters reuse.
        return redact_secrets(super().formatException(ei))

    @override
    def formatStack(self, stack_info: str) -> str:
        return redact_secrets(super().formatStack(stack_info))
