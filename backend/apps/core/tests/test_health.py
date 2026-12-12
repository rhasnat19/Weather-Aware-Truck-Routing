from django.core.management import call_command
from django.urls import reverse
from rest_framework.test import APIClient


def test_health_returns_ok() -> None:
    response = APIClient().get(reverse("health"))

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "dev"}


def test_openapi_schema_is_valid() -> None:
    # Guards the contract the frontend types are generated from.
    call_command("spectacular", "--validate", "--fail-on-warn", "--file", "/dev/null")
