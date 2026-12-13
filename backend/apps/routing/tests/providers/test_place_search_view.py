import copy
import json

import httpx
import pytest
from pytest_django import Settings
from rest_framework.test import APIClient

from apps.routing import wiring
from apps.routing.providers.tomtom_search import TomTomPlaceSearch
from apps.routing.tests.providers.doubles import (
    ScriptedProvider,
    SleepRecorder,
    fixture_json,
    raw_reply,
)


@pytest.fixture(params=[False, True], ids=["debug-off", "debug-on"])
def debug(request: pytest.FixtureRequest, settings: Settings) -> bool:
    settings.DEBUG = request.param
    return bool(request.param)


def _search_with_reply(monkeypatch: pytest.MonkeyPatch, text: str) -> ScriptedProvider:
    provider = ScriptedProvider(raw_reply(200, text))
    adapter = TomTomPlaceSearch(transport=provider.transport, sleep=SleepRecorder())
    monkeypatch.setattr(wiring, "place_search_provider", lambda: adapter)
    return provider


def test_a_label_with_a_lone_surrogate_is_cleaned_and_the_view_answers_200(
    monkeypatch: pytest.MonkeyPatch, debug: bool
) -> None:
    body = copy.deepcopy(fixture_json("tomtom/search_dallas.json"))
    assert isinstance(body, dict)
    body["results"][0]["address"]["freeformAddress"] = "Dal\ud800las, TX"
    provider = _search_with_reply(monkeypatch, json.dumps(body))

    response = APIClient(raise_request_exception=False).get("/api/v1/places/", {"q": "dallas"})

    assert len(provider.requests) == 1
    assert response.status_code == 200
    assert response.json()["results"][0]["label"] == "Dallas, TX, United States"


def test_a_coordinate_too_large_for_a_float_drops_that_result_and_the_view_answers_200(
    monkeypatch: pytest.MonkeyPatch, debug: bool
) -> None:
    text = json.dumps(fixture_json("tomtom/search_dallas.json")).replace(
        '"lat": 32.7767', f'"lat": {"9" * 400}', 1
    )
    assert "9" * 400 in text
    _search_with_reply(monkeypatch, text)

    response = APIClient(raise_request_exception=False).get("/api/v1/places/", {"q": "dallas"})

    assert response.status_code == 200
    labels = [result["label"] for result in response.json()["results"]]
    assert labels[0] == "100 Main Street, Dallas, TX 75000, United States"


def test_a_place_search_read_timeout_answers_503_provider_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    provider = ScriptedProvider(httpx.ReadTimeout("read timed out"))
    adapter = TomTomPlaceSearch(transport=provider.transport, sleep=SleepRecorder())
    monkeypatch.setattr(wiring, "place_search_provider", lambda: adapter)

    response = APIClient().get("/api/v1/places/", {"q": "dallas"})

    assert response.status_code == 503
    assert response.json()["code"] == "provider_unavailable"
    assert len(provider.requests) == 1
