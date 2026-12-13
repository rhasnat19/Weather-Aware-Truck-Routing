from django.conf import settings as django_settings
from pytest_django import Settings
from rest_framework.test import APIClient

ALLOWED = "https://app.example.test"


def test_cors_is_an_explicit_allow_list() -> None:
    assert getattr(django_settings, "CORS_ALLOW_ALL_ORIGINS", False) is False
    assert getattr(django_settings, "CORS_ALLOWED_ORIGIN_REGEXES", []) == []
    assert "*" not in django_settings.CORS_ALLOWED_ORIGINS


def test_an_origin_on_the_list_is_allowed_and_any_other_is_not(settings: Settings) -> None:
    settings.CORS_ALLOWED_ORIGINS = [ALLOWED]
    client = APIClient()

    allowed = client.get("/api/v1/health/", headers={"Origin": ALLOWED})
    other = client.get("/api/v1/health/", headers={"Origin": "https://attacker.example"})

    assert allowed["Access-Control-Allow-Origin"] == ALLOWED
    assert "Access-Control-Allow-Origin" not in other
