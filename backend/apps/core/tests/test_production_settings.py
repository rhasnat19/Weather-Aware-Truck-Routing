import json
import re
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest
from django.conf import settings

BACKEND = Path(settings.BASE_DIR)
# Settings are read at import: each case is a fresh process given only these variables.
DEVELOPMENT_ENV = {"PATH": "/usr/bin:/bin", "DJANGO_READ_ENV_FILE": "false"}
PRODUCTION_ENV = {
    **DEVELOPMENT_ENV,
    "DJANGO_PRODUCTION": "true",
    "DJANGO_DEBUG": "false",
    "DJANGO_SECRET_KEY": "test-only-placeholder-secret-for-the-deploy-check-0123456789",
    "DJANGO_ALLOWED_HOSTS": "api.example.test",
    "CORS_ALLOWED_ORIGINS": "https://app.example.test",
    "CSRF_TRUSTED_ORIGINS": "https://app.example.test",
    "TOMTOM_API_KEY": "test-key-123",
    "API_NUM_PROXIES": "1",
    "DJANGO_LOG_LEVEL": "WARNING",
}
# A full 40-character commit id, as Render gives it; its first seven characters are the short id.
DEPLOYED_COMMIT = "abc1234" + "0" * 33


def _run(
    *args: str,
    base: Mapping[str, str] = PRODUCTION_ENV,
    overrides: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *args],
        cwd=BACKEND,
        env={**base, **(overrides or {})},
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def test_production_settings_pass_the_deploy_check() -> None:
    result = _run("manage.py", "check", "--deploy", "--fail-level", "WARNING")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "no issues" in result.stdout


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"DJANGO_DEBUG": "true"}, "DJANGO_DEBUG must be false"),
        ({"DJANGO_SECRET_KEY": "django-insecure-" + "x" * 50}, "Set a real DJANGO_SECRET_KEY"),
        ({"DJANGO_SECRET_KEY": "test-only-secret-too-short"}, "at least 50 characters"),
        ({"DJANGO_ALLOWED_HOSTS": "api.example.test,*"}, "not \\*"),
        ({"API_NUM_PROXIES": ""}, "Set API_NUM_PROXIES"),
        ({"TOMTOM_API_KEY": ""}, "Set TOMTOM_API_KEY"),
    ],
    ids=["debug", "insecure-key", "short-key", "wildcard-host", "no-proxy-count", "no-tomtom-key"],
)
def test_the_production_guard_refuses_unsafe_settings(
    overrides: dict[str, str], message: str
) -> None:
    result = _run("-c", "import config.settings", overrides=overrides)

    assert result.returncode != 0
    assert "ImproperlyConfigured" in result.stderr
    assert re.search(message, result.stderr)


def test_the_guard_accepts_the_placeholders() -> None:
    result = _run("-c", "import config.settings")

    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "base", [DEVELOPMENT_ENV, PRODUCTION_ENV], ids=["development", "production"]
)
def test_a_negative_proxy_count_is_refused_in_every_mode(base: dict[str, str]) -> None:
    result = _run("-c", "import config.settings", base=base, overrides={"API_NUM_PROXIES": "-1"})

    assert result.returncode != 0
    assert "API_NUM_PROXIES must be 0 or more" in result.stderr


def test_the_default_throttle_rates() -> None:
    script = (
        "import json, config.settings as s; "
        "print(json.dumps(s.REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']))"
    )

    result = _run("-c", script, base=DEVELOPMENT_ENV)

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "anon": "120/min",
        "route-plan": "10/min",
        "place-search": "60/min",
        "route-plan-daily": "100/day",
        "place-search-daily": "300/day",
    }


@pytest.mark.parametrize(
    ("overrides", "version"),
    [
        (
            {"APP_VERSION": "release-2026-12", "RENDER_GIT_COMMIT": DEPLOYED_COMMIT},
            "release-2026-12",
        ),
        ({"RENDER_GIT_COMMIT": DEPLOYED_COMMIT}, "abc1234"),
        ({"APP_VERSION": "", "RENDER_GIT_COMMIT": DEPLOYED_COMMIT}, "abc1234"),
        ({}, "dev"),
        ({"APP_VERSION": "", "RENDER_GIT_COMMIT": ""}, "dev"),
    ],
    ids=["explicit-whole", "deployed-commit-short", "empty-explicit", "neither", "both-empty"],
)
def test_the_app_version_falls_back_to_the_short_deployed_commit_then_dev(
    overrides: dict[str, str], version: str
) -> None:
    script = "import config.settings as s; print(s.APP_VERSION)"

    result = _run("-c", script, base=DEVELOPMENT_ENV, overrides=overrides)

    assert result.returncode == 0, result.stderr
    assert result.stdout == version + "\n"


# Each refused value carries "marker" so a test can tell if the error repeated it.
REFUSED_FORECAST_URLS = {
    "plain-http": "http://marker.example/v1/forecast",
    "query": "https://marker.example/v1/forecast?x=1",
    "fragment": "https://marker.example/v1/forecast#f",
    "user-info": "https://user:pw@marker.example/v1/forecast",
    "no-host": "https:///marker/v1/forecast",
    "bad-port": "https://marker.example:abc/v1/forecast",
    "tab": "https://marker.example/v1/\tforecast",
    "bare-question-mark": "https://marker.example/v1/forecast?",
    "bare-hash": "https://marker.example/v1/forecast#",
    "empty-user-info": "https://@marker.example/v1/forecast",
    "port-zero": "https://marker.example:0/v1/forecast",
    "inner-space": "https://marker.example/v1/ forecast",
}


@pytest.mark.parametrize("base", [DEVELOPMENT_ENV, PRODUCTION_ENV], ids=["dev", "prod"])
@pytest.mark.parametrize("value", REFUSED_FORECAST_URLS.values(), ids=list(REFUSED_FORECAST_URLS))
def test_a_forecast_url_that_is_not_plain_https_is_refused_without_echoing_it(
    base: dict[str, str], value: str
) -> None:
    result = _run(
        "-c", "import config.settings", base=base, overrides={"OPEN_METEO_FORECAST_URL": value}
    )

    assert result.returncode != 0
    assert "ImproperlyConfigured" in result.stderr
    assert "OPEN_METEO_FORECAST_URL must be https" in result.stderr
    assert "marker" not in result.stderr


@pytest.mark.parametrize(
    ("overrides", "url"),
    [
        ({}, "https://api.open-meteo.com/v1/forecast"),
        ({"OPEN_METEO_FORECAST_URL": ""}, "https://api.open-meteo.com/v1/forecast"),
        ({"OPEN_METEO_FORECAST_URL": "  "}, "https://api.open-meteo.com/v1/forecast"),
        (
            {"OPEN_METEO_FORECAST_URL": "https://relay.example/v1/forecast"},
            "https://relay.example/v1/forecast",
        ),
    ],
    ids=["unset", "empty", "blank", "relay"],
)
def test_the_forecast_url_defaults_to_open_meteo_and_takes_a_relay(
    overrides: dict[str, str], url: str
) -> None:
    script = "import config.settings as s; print(s.OPEN_METEO_FORECAST_URL)"

    result = _run("-c", script, base=DEVELOPMENT_ENV, overrides=overrides)

    assert result.returncode == 0, result.stderr
    assert result.stdout == url + "\n"
