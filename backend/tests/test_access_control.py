import secrets

import pytest
from conftest import random_pin, staff_doc

from app.services import auth

NOT_AUTHENTICATED = (401, {"detail": "Not authenticated"})
FORBIDDEN = (403, {"detail": "Forbidden"})
PROTECTED = [
    ("GET", "/api/areas"),
    ("GET", "/api/auth/me"),
    ("GET", "/api/staff"),
    ("GET", "/api/staff/{id}"),
    ("PUT", "/api/staff/{id}/pin"),
]


@pytest.fixture
def anonymous(make_client):
    return make_client()


def call(client, repos, method, path, headers=None):
    path = path.replace("{id}", staff_doc(repos, "ST-115")["id"])
    body = {"pin": random_pin()} if method == "PUT" else None
    response = client.request(method, path, json=body, headers=headers)
    return response.status_code, response.json() if response.content else None


@pytest.mark.parametrize("method, path", PROTECTED)
@pytest.mark.parametrize("headers", [None, {"Authorization": "Bearer not-a-token"}])
def test_needs_a_valid_token(anonymous, repos, method, path, headers):
    assert call(anonymous, repos, method, path, headers) == NOT_AUTHENTICATED


@pytest.mark.parametrize(
    "employee_no, group, method, path",
    [
        ("ST-104", None, "GET", "/api/staff"),
        ("ST-104", None, "GET", "/api/staff/{id}"),
        ("ST-201", "PACKING", "GET", "/api/staff"),
        ("ST-201", "PACKING", "GET", "/api/staff/{id}"),
        ("ST-104", None, "PUT", "/api/staff/{id}/pin"),
        ("ST-201", "PACKING", "PUT", "/api/staff/{id}/pin"),
        ("F-012", None, "PUT", "/api/staff/{id}/pin"),
    ],
)
def test_wrong_role(anonymous, repos, sign_in, employee_no, group, method, path):
    headers = sign_in(anonymous, employee_no, group)
    assert call(anonymous, repos, method, path, headers) == FORBIDDEN


@pytest.mark.parametrize(
    "employee_no, group",
    [("S-001", None), ("F-012", None), ("ST-104", None), ("ST-201", "PACKING")],
)
def test_any_session_reaches_areas_and_me(anonymous, sign_in, employee_no, group):
    headers = sign_in(anonymous, employee_no, group)
    assert anonymous.get("/api/areas", headers=headers).status_code == 200
    me = anonymous.get("/api/auth/me", headers=headers).json()
    assert set(me) == {"id", "displayName", "role"}


def test_foreman_reads_staff(anonymous, sign_in):
    headers = sign_in(anonymous, "F-012")
    assert anonymous.get("/api/staff", headers=headers).status_code == 200


@pytest.mark.parametrize("path", ["/api/health", "/api/shifts/current", "/api/roles"])
def test_public_endpoints(anonymous, path):
    assert anonymous.get(path).status_code == 200


def test_expired_token(anonymous, sign_in, monkeypatch):
    real_clock = auth.clock
    monkeypatch.setattr(auth, "clock", lambda: real_clock() - 481 * 60)
    headers = sign_in(anonymous, "S-001")
    monkeypatch.setattr(auth, "clock", real_clock)
    response = anonymous.get("/api/auth/me", headers=headers)
    assert (response.status_code, response.json()) == NOT_AUTHENTICATED


def test_token_signed_with_another_secret(make_client, sign_in):
    headers = sign_in(make_client(jwt_secret=secrets.token_urlsafe(48)), "S-001")
    other = make_client(jwt_secret=secrets.token_urlsafe(48))
    response = other.get("/api/auth/me", headers=headers)
    assert (response.status_code, response.json()) == NOT_AUTHENTICATED


def test_deactivated_staff_lose_access(anonymous, sign_in, repos):
    headers = sign_in(anonymous, "F-012")
    staff_doc(repos, "F-012")["active"] = False
    response = anonymous.get("/api/auth/me", headers=headers)
    assert (response.status_code, response.json()) == NOT_AUTHENTICATED


@pytest.mark.parametrize("secret", ["", "x" * 31], ids=["missing", "short"])
def test_production_needs_a_strong_secret(make_client, secret):
    with pytest.raises(RuntimeError):
        make_client(app_env="production", jwt_secret=secret)


@pytest.mark.parametrize("method", ["POST", "PUT"])
def test_cors_allows_sign_in_and_authorization(make_client, method):
    client = make_client(app_env="production")
    response = client.options(
        "/api/auth/login",
        headers={
            "Origin": "https://allowed.example",
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "Authorization",
        },
    )
    assert response.status_code == 200
    assert "authorization" in response.headers["access-control-allow-headers"].lower()
