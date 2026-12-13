from collections.abc import Mapping
from typing import IO, Any, override

from rest_framework import parsers
from rest_framework.exceptions import ParseError


class NestingSafeJSONParser(parsers.JSONParser):
    """DRF's JSON parser; a body nested past the recursion limit is a 400, not a 500."""

    @override
    def parse(
        self,
        stream: IO[Any],
        media_type: str | None = None,
        parser_context: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        try:
            return super().parse(stream, media_type, parser_context)
        except RecursionError:
            raise ParseError("JSON parse error - nested too deeply") from None
