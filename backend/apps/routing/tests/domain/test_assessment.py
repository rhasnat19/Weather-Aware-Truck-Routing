import math

import pytest

from apps.routing.domain.assessment import Assessment, NoForecastReason, assess
from apps.routing.domain.plan import Weather
from apps.routing.domain.risk import RiskLevel, WeatherSample, weather_sample


@pytest.mark.parametrize(
    ("missing", "sentence"),
    [
        (NoForecastReason.BEYOND_HORIZON, "ETA is beyond the forecast horizon"),
        (NoForecastReason.NOT_PUBLISHED, "No forecast published for this hour"),
        (NoForecastReason.UNAVAILABLE, "Forecast unavailable"),
    ],
    ids=lambda v: v.name if isinstance(v, NoForecastReason) else "",
)
def test_no_sample_is_no_forecast_never_low(missing: NoForecastReason, sentence: str) -> None:
    assessment = assess(None, load_lb=25_000, missing_reason=missing)

    assert assessment == Assessment(weather=None, risk_level=None, reason=sentence)


def test_assessment_reports_each_conditions_own_level_and_the_final_level() -> None:
    windy = WeatherSample(wind_mph=38.0, gust_mph=51.0, rain_in_hr=0.05, snow_in_hr=0.0)

    assessment = assess(windy, load_lb=42_000, missing_reason=NoForecastReason.UNAVAILABLE)

    assert assessment == Assessment(
        weather=Weather(
            wind_mph=38.0,
            gust_mph=51.0,
            rain_in_hr=0.05,
            snow_in_hr=0.0,
            wind_level=RiskLevel.HIGH,
            rain_level=RiskLevel.LOW,
            snow_level=RiskLevel.LOW,
        ),
        risk_level=RiskLevel.SEVERE,
        reason="Wind 35\N{EN DASH}44 mph with load over 40,000 lb",
    )


def test_weather_sample_keeps_usable_provider_values() -> None:
    built = weather_sample(wind_mph=12.0, gust_mph=20.0, rain_in_hr=0.1, snow_in_hr=0.0)

    assert built == WeatherSample(wind_mph=12.0, gust_mph=20.0, rain_in_hr=0.1, snow_in_hr=0.0)


@pytest.mark.parametrize(
    ("wind", "rain", "snow"),
    [
        (None, 0.0, 0.0),
        (math.nan, 0.0, 0.0),
        (10.0, -0.01, 0.0),
        (10.0, 0.0, math.inf),
    ],
    ids=["missing-wind", "nan-wind", "negative-rain", "infinite-snow"],
)
def test_weather_sample_is_no_forecast_when_a_rule_value_is_unusable(
    wind: float | None, rain: float | None, snow: float | None
) -> None:
    assert weather_sample(wind_mph=wind, gust_mph=30.0, rain_in_hr=rain, snow_in_hr=snow) is None


@pytest.mark.parametrize("gust", [None, math.nan, -3.0], ids=["missing", "nan", "negative"])
def test_weather_sample_drops_only_an_unusable_gust(gust: float | None) -> None:
    built = weather_sample(wind_mph=12.0, gust_mph=gust, rain_in_hr=0.0, snow_in_hr=0.0)

    assert built == WeatherSample(wind_mph=12.0, gust_mph=None, rain_in_hr=0.0, snow_in_hr=0.0)
