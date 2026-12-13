"""Checks for untrusted provider JSON. Failures name the field path, never its value."""

import math
from collections.abc import Mapping, Sequence

from apps.routing.exceptions import ProviderPayloadError


def mapping_at(value: object, path: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise ProviderPayloadError(path)
    return value


def list_at(value: object, path: str, *, min_length: int = 0) -> Sequence[object]:
    if not isinstance(value, list) or len(value) < min_length:
        raise ProviderPayloadError(path)
    return value


def number_or_none(value: object) -> float | None:
    """A finite JSON number; bools, strings, NaN and infinities are not numbers here."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        # An integer too large for a float, such as one with 400 digits.
        return None
    return number if math.isfinite(number) else None


def number_at(value: object, path: str, *, minimum: float, maximum: float = math.inf) -> float:
    number = number_or_none(value)
    if number is None or not minimum <= number <= maximum:
        raise ProviderPayloadError(path)
    return number


def int_at(value: object, path: str, *, minimum: int, maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ProviderPayloadError(path)
    if maximum is not None and value > maximum:
        raise ProviderPayloadError(path)
    return value


def str_or_empty(value: object) -> str:
    return value if isinstance(value, str) else ""
