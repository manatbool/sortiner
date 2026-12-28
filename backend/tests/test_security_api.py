import importlib

import pytest


def test_at_is_ignored_in_production(make_client):
    client = make_client(app_env="production")
    response = client.get("/api/shifts/current", params={"at": "2000-01-03T10:00"})
    assert response.status_code == 200
    assert not response.json()["serverTime"].startswith("2000")
    assert client.get("/api/shifts/current", params={"at": "not-a-date"}).status_code == 200


def test_server_error_is_generic(client, caplog):
    def broken():
        raise RuntimeError("connection detail that must stay private")

    shifts = importlib.import_module("app.routes.shifts")
    client.app.dependency_overrides[shifts.get_repositories] = broken
    response = client.get("/api/staff")
    assert (response.status_code, response.json()) == (500, {"detail": "Internal server error"})
    assert "must stay private" not in caplog.text


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_docs_are_disabled(client, path):
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("configured", ["*", "https://allowed.example,*", ""])
def test_production_cors_never_allows_any_origin(make_client, configured):
    client = make_client(app_env="production", cors_origins=configured)
    response = client.get("/api/health", headers={"Origin": "https://other.example"})
    assert "access-control-allow-origin" not in response.headers


def test_production_cors_allows_the_configured_origin(make_client):
    client = make_client(app_env="production", cors_origins="https://allowed.example")
    response = client.get("/api/health", headers={"Origin": "https://allowed.example"})
    assert response.headers["access-control-allow-origin"] == "https://allowed.example"
