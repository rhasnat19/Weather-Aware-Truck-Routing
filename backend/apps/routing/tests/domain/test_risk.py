import math

import pytest

from apps.routing.domain.risk import (
    LOAD_RULES,
    RiskLevel,
    WeatherSample,
    classify_rain,
    classify_sample,
    classify_snow,
    classify_wind,
    matching_load_rule,
)

L, M, H, S, N = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)
LIGHT_LOAD = 20_000


def sample(
    wind: float = 0.0, rain: float = 0.0, snow: float = 0.0, gust: float | None = None
) -> WeatherSample:
    return WeatherSample(wind_mph=wind, gust_mph=gust, rain_in_hr=rain, snow_in_hr=snow)


@pytest.mark.parametrize(
    ("mph", "expected"),
    [
        (0.0, L),
        (24.9, L),
        (25.0, M),
        (34.9, M),
        (35.0, H),
        (44.9, H),
        (45.0, S),
        (54.9, S),
        (55.0, N),
        (90.0, N),
    ],
    ids=lambda v: str(v),
)
def test_wind_bands_include_their_lower_edge(mph: float, expected: RiskLevel) -> None:
    assert classify_wind(mph) is expected


@pytest.mark.parametrize(
    ("in_hr", "expected"),
    [
        (0.0, L),
        (0.0999, L),
        (0.10, M),
        (0.2499, M),
        (0.25, H),
        (0.4999, H),
        (0.50, S),
        (1.00, S),
        (1.0001, N),
    ],
    ids=lambda v: str(v),
)
def test_rain_bands_put_shared_edges_in_the_more_severe_band(
    in_hr: float, expected: RiskLevel
) -> None:
    assert classify_rain(in_hr) is expected


@pytest.mark.parametrize(
    ("in_hr", "expected"),
    [
        (0.0, L),
        (0.4999, L),
        (0.5, M),
        (0.9999, M),
        (1.0, H),
        (1.9999, H),
        (2.0, S),
        (3.0, S),
        (3.0001, N),
    ],
    ids=lambda v: str(v),
)
def test_snow_bands_put_shared_edges_in_the_more_severe_band(
    in_hr: float, expected: RiskLevel
) -> None:
    assert classify_snow(in_hr) is expected


LOADS_LB = (30_000, 30_001, 40_000, 40_001)
# Expected level at each wind edge for each load in LOADS_LB.
LOAD_MATRIX = {
    24.9: (L, L, L, L),
    25.0: (M, M, M, M),
    34.9: (M, M, M, M),
    35.0: (H, H, H, S),
    44.9: (H, H, H, S),
    45.0: (S, N, N, N),
    54.9: (S, N, N, N),
    55.0: (N, N, N, N),
}


@pytest.mark.parametrize(
    ("wind", "load_lb", "level"),
    [
        (wind, load, level)
        for wind, levels in LOAD_MATRIX.items()
        for load, level in zip(LOADS_LB, levels, strict=True)
    ],
    ids=lambda v: str(v),
)
def test_every_load_edge_against_every_wind_edge(
    wind: float, load_lb: int, level: RiskLevel
) -> None:
    assert classify_sample(sample(wind=wind), load_lb=load_lb).level is level


@pytest.mark.parametrize(
    ("wind", "load_lb", "level", "reason"),
    [
        (24.9, 1_000_000, L, "All below thresholds"),
        (34.9, 40_001, M, "Wind in Moderate band"),
        (35.0, 30_001, H, "Wind in High band"),
        (35.0, 40_000, H, "Wind in High band"),
        (35.0, 40_001, S, "Wind 35\N{EN DASH}44 mph with load over 40,000 lb"),
        (44.9, 40_000, H, "Wind in High band"),
        (44.9, 40_001, S, "Wind 35\N{EN DASH}44 mph with load over 40,000 lb"),
        (45.0, 30_000, S, "Wind in Severe band"),
        (45.0, 30_001, N, "Wind 45\N{EN DASH}54 mph with load over 30,000 lb"),
        (45.0, 40_001, N, "Wind 45\N{EN DASH}54 mph with load over 30,000 lb"),
        (54.9, 30_000, S, "Wind in Severe band"),
        (54.9, 30_001, N, "Wind 45\N{EN DASH}54 mph with load over 30,000 lb"),
        (55.0, 1, N, "Wind 55 mph or more"),
        (55.0, 30_000, N, "Wind 55 mph or more"),
        (55.0, 40_001, N, "Wind 55 mph or more"),
    ],
    ids=lambda v: str(v),
)
def test_load_rule_reasons_against_each_wind_band(
    wind: float, load_lb: int, level: RiskLevel, reason: str
) -> None:
    classification = classify_sample(sample(wind=wind), load_lb=load_lb)

    assert (classification.level, classification.reason) == (level, reason)


def test_load_rule_leaves_each_conditions_own_level_untouched() -> None:
    classification = classify_sample(sample(wind=38.0), load_lb=42_000)

    assert classification.level is S
    assert (classification.wind_level, classification.rain_level, classification.snow_level) == (
        H,
        L,
        L,
    )


@pytest.mark.parametrize(
    ("weather", "load_lb", "level", "reason"),
    [
        (sample(wind=36.0, snow=3.5), 45_000, N, "Snow over 3.0 in/hr"),
        (sample(wind=46.0, rain=1.2), 45_000, N, "Rain over 1.00 in/hr"),
        (sample(wind=38.0, rain=0.6), 45_000, S, "Rain in Severe band"),
        (sample(wind=48.0, snow=3.5), 45_000, N, "Snow over 3.0 in/hr"),
    ],
    ids=["snow-no-travel", "rain-no-travel", "rain-already-severe", "snow-ties-load-rule"],
)
def test_load_rules_never_lower_a_level_or_claim_one_they_did_not_raise(
    weather: WeatherSample, load_lb: int, level: RiskLevel, reason: str
) -> None:
    classification = classify_sample(weather, load_lb=load_lb)

    assert (classification.level, classification.reason) == (level, reason)


@pytest.mark.parametrize(
    ("weather", "reason"),
    [
        (sample(), "All below thresholds"),
        (sample(wind=27.0), "Wind in Moderate band"),
        (sample(wind=40.0), "Wind in High band"),
        (sample(wind=50.0), "Wind in Severe band"),
        (sample(wind=60.0), "Wind 55 mph or more"),
        (sample(rain=0.18), "Rain in Moderate band"),
        (sample(rain=0.36), "Rain in High band"),
        (sample(rain=0.75), "Rain in Severe band"),
        (sample(rain=1.5), "Rain over 1.00 in/hr"),
        (sample(snow=0.7), "Snow in Moderate band"),
        (sample(snow=1.4), "Snow in High band"),
        (sample(snow=2.5), "Snow in Severe band"),
        (sample(snow=4.0), "Snow over 3.0 in/hr"),
        (sample(wind=27.0, rain=0.36), "Rain in High band"),
        (sample(wind=40.0, rain=0.36), "Wind and rain in High band"),
        (sample(rain=0.75, snow=2.5), "Rain and snow in Severe band"),
        (sample(wind=30.0, rain=0.2, snow=0.6), "Wind, rain and snow in Moderate band"),
        (sample(wind=60.0, rain=1.5), "Wind 55 mph or more and rain over 1.00 in/hr"),
        (
            sample(wind=60.0, rain=1.5, snow=4.0),
            "Wind 55 mph or more, rain over 1.00 in/hr and snow over 3.0 in/hr",
        ),
    ],
    ids=lambda v: v if isinstance(v, str) else "",
)
def test_reason_names_the_conditions_at_the_worst_level(
    weather: WeatherSample, reason: str
) -> None:
    assert classify_sample(weather, load_lb=LIGHT_LOAD).reason == reason


def test_level_is_the_worst_of_the_three_conditions() -> None:
    classification = classify_sample(sample(wind=27.0, rain=0.3, snow=2.2), load_lb=LIGHT_LOAD)

    assert (classification.weather_level, classification.level) == (S, S)


def test_gusts_never_change_the_level() -> None:
    calm_with_gusts = sample(wind=20.0, gust=70.0)

    assert classify_sample(calm_with_gusts, load_lb=45_000).level is L


def test_every_load_rule_matches_only_its_own_wind_range_and_load() -> None:
    for rule in LOAD_RULES:
        assert matching_load_rule(wind_mph=rule.min_wind_mph, load_lb=rule.over_load_lb + 1) is rule
        assert matching_load_rule(wind_mph=rule.min_wind_mph, load_lb=rule.over_load_lb) is None


@pytest.mark.parametrize(
    ("wind", "gust", "rain", "snow"),
    [
        (-1.0, None, 0.0, 0.0),
        (10.0, None, math.nan, 0.0),
        (10.0, None, 0.0, math.inf),
        (10.0, -0.5, 0.0, 0.0),
    ],
    ids=["negative-wind", "nan-rain", "inf-snow", "negative-gust"],
)
def test_weather_sample_refuses_values_the_rules_cannot_read(
    wind: float, gust: float | None, rain: float, snow: float
) -> None:
    with pytest.raises(ValueError, match="finite and not negative"):
        WeatherSample(wind_mph=wind, gust_mph=gust, rain_in_hr=rain, snow_in_hr=snow)
