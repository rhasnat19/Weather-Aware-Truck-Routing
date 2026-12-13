import socket
from collections.abc import Iterator
from typing import NoReturn

import pytest
from django.core.cache import caches
from pytest_django import Settings


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--update-fixtures",
        action="store_true",
        default=False,
        help="Rewrite the frontend fixtures in frontend/src/test/fixtures/ from the sample plans.",
    )


@pytest.fixture
def update_fixtures(request: pytest.FixtureRequest) -> bool:
    return bool(request.config.getoption("--update-fixtures"))


@pytest.fixture(autouse=True)
def _fake_provider_keys(settings: Settings) -> None:
    # Settings load the local env file, so a real key would otherwise reach the tests.
    settings.TOMTOM_API_KEY = "test-key-123"


@pytest.fixture(autouse=True)
def _default_forecast_url(settings: Settings) -> None:
    # A relay set in the local env file would otherwise move every forecast request under test.
    settings.OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


@pytest.fixture(autouse=True)
def _block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> NoReturn:
        raise RuntimeError("Network access is blocked in tests; use a fake provider.")

    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)


@pytest.fixture(autouse=True)
def _clear_cache() -> Iterator[None]:
    # Every alias: throttle counters in the default cache, forecasts in their own.
    for each in caches.all():
        each.clear()
    yield
    for each in caches.all():
        each.clear()
