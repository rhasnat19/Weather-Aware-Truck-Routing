import logging

from rest_framework.test import APIClient


def test_httpx_request_lines_stay_out_of_logs_at_debug() -> None:
    root = logging.getLogger()
    previous = root.level
    root.setLevel(logging.DEBUG)
    try:
        enabled = {
            name: logging.getLogger(name).isEnabledFor(logging.INFO)
            for name in ("httpx", "httpcore", "httpcore.connection")
        }
    finally:
        root.setLevel(previous)

    assert enabled == {"httpx": False, "httpcore": False, "httpcore.connection": False}


def test_swagger_ui_loads_one_pinned_version() -> None:
    response = APIClient().get("/api/docs/")

    html = response.content.decode()
    assert response.status_code == 200
    assert "swagger-ui-dist@5.36.0/swagger-ui-bundle.js" in html
    assert "swagger-ui-dist@5.36.0/favicon-32x32.png" in html
    assert "@latest" not in html


def test_schema_lists_only_real_endpoints() -> None:
    schema = APIClient().get("/api/schema/", {"format": "json"}).json()

    assert set(schema["paths"]) == {"/api/v1/health/", "/api/v1/places/", "/api/v1/routes/plan/"}
