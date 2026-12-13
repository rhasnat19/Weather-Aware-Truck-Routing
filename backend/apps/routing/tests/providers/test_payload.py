import pytest

from apps.routing.providers.payload import number_or_none


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (1, 1.0),
        (-2.5, -2.5),
        (0, 0.0),
        (float("nan"), None),
        (float("inf"), None),
        (float("-inf"), None),
        (10**400, None),
        (-(10**400), None),
        (True, None),
        ("1", None),
        (None, None),
        ([1], None),
    ],
    ids=[
        "int",
        "float",
        "zero",
        "nan",
        "infinity",
        "minus-infinity",
        "too-large-for-a-float",
        "too-small-for-a-float",
        "bool",
        "string",
        "null",
        "list",
    ],
)
def test_only_finite_json_numbers_are_numbers(value: object, expected: float | None) -> None:
    assert number_or_none(value) == expected
