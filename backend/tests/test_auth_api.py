import logging
import re

import pytest
from conftest import other_pin, random_pin, staff_doc

import set_pin
from app.config import get_settings
from app.services import auth

INVALID = (401, {"detail": "Invalid credentials"})


@pytest.fixture
def anonymous(make_client):
    return make_client()


@pytest.fixture
def now(monkeypatch):
    """A clock the test can move."""
    value = [auth.clock()]
    monkeypatch.setattr(auth, "clock", lambda: value[0])
    return value


def login(client, pin, employee_no=None, group=None, **kwargs):
    identifier = {"terminalGroup": group} if group else {"employeeNo": employee_no}
    return client.post("/api/auth/login", json={**identifier, "pin": pin}, **kwargs)


def outcome(response):
    return response.status_code, response.json()


@pytest.mark.parametrize("employee_no", ["S-001", "F-012", "ST-104"])
def test_employee_number_and_pin(anonymous, give_pin, repos, employee_no):
    response = login(anonymous, give_pin(employee_no), employee_no)
    member = staff_doc(repos, employee_no)
    assert response.status_code == 200
    assert set(response.json()) == {"token", "expiresAt", "staff"}
    assert response.json()["staff"] == {
        "id": member["id"],
        "displayName": member["name"],
        "role": member["role"],
    }


def test_packer_signs_in_with_pin_and_group(anonymous, give_pin):
    response = login(anonymous, give_pin("ST-201"), group="PACKING")
    assert response.status_code == 200
    assert response.json()["staff"]["displayName"] == "Elena Morales"


def test_each_access_type_accepts_only_its_own_path(anonymous, give_pin):
    assert outcome(login(anonymous, give_pin("ST-201"), "ST-201")) == INVALID
    assert outcome(login(anonymous, give_pin("ST-104"), group="LASER")) == INVALID


def test_failures_look_the_same(anonymous, give_pin, repos):
    pin, packer_pin = give_pin("F-012"), give_pin("ST-201")
    inactive_pin = give_pin("F-018")
    staff_doc(repos, "F-018")["active"] = False
    responses = [
        login(anonymous, other_pin(pin), "F-012"),
        login(anonymous, pin, "X-999"),
        login(anonymous, inactive_pin, "F-018"),
        login(anonymous, packer_pin, group="CRANE"),
        login(anonymous, packer_pin, group="UNKNOWN"),
    ]
    assert [outcome(r) for r in responses] == [INVALID] * 5


def test_lockout_and_unlock(anonymous, give_pin, now):
    pin = give_pin("F-012")
    for _ in range(5):
        assert outcome(login(anonymous, other_pin(pin), "F-012")) == INVALID
    assert outcome(login(anonymous, pin, "F-012")) == INVALID
    now[0] += 15 * 60 - 1
    assert outcome(login(anonymous, pin, "F-012")) == INVALID
    now[0] += 2
    assert login(anonymous, pin, "F-012").status_code == 200


def test_success_clears_the_employee_count(anonymous, give_pin):
    pin = give_pin("F-012")
    for _ in range(2):
        for _ in range(4):
            login(anonymous, other_pin(pin), "F-012")
        assert login(anonymous, pin, "F-012").status_code == 200


def test_success_does_not_clear_the_terminal_count(anonymous, give_pin):
    pin = give_pin("ST-201")
    wrong = other_pin(pin)
    for _ in range(4):
        login(anonymous, wrong, group="PACKING")
    assert login(anonymous, pin, group="PACKING").status_code == 200
    assert login(anonymous, pin, group="PACKING").status_code == 200
    login(anonymous, wrong, group="PACKING")
    assert outcome(login(anonymous, pin, group="PACKING")) == INVALID


def test_lockout_is_per_client_address(make_client, give_pin, monkeypatch):
    client = make_client()
    monkeypatch.setenv("TRUSTED_PROXY_COUNT", "1")
    get_settings.cache_clear()
    pin = give_pin("F-012")
    first, second = {"X-Forwarded-For": "10.0.0.1"}, {"X-Forwarded-For": "10.0.0.2"}
    for _ in range(5):
        login(client, other_pin(pin), "F-012", headers=first)
    assert outcome(login(client, pin, "F-012", headers=first)) == INVALID
    assert login(client, pin, "F-012", headers=second).status_code == 200


def test_forwarded_header_is_ignored_without_trusted_proxies(anonymous, give_pin):
    pin = give_pin("F-012")
    for n in range(5):
        login(anonymous, other_pin(pin), "F-012", headers={"X-Forwarded-For": f"10.0.0.{n}"})
    assert outcome(login(anonymous, pin, "F-012")) == INVALID


@pytest.mark.parametrize("pin", [random_pin(3), random_pin(7), "abcd", ""], ids=["short", "long", "letters", "empty"])
def test_pin_format(client, repos, pin):
    invalid = (422, {"detail": "Invalid request"})
    assert outcome(login(client, pin, "F-012")) == invalid
    member = staff_doc(repos, "F-012")
    assert outcome(client.put(f"/api/staff/{member['id']}/pin", json={"pin": pin})) == invalid


@pytest.mark.parametrize("body", [{}, {"employeeNo": "F-012", "terminalGroup": "PACKING"}])
def test_exactly_one_identifier(anonymous, body):
    response = anonymous.post("/api/auth/login", json={**body, "pin": random_pin()})
    assert outcome(response) == (422, {"detail": "Invalid request"})


def test_duplicate_pin_in_a_group_is_rejected(client, give_pin, repos):
    pin = give_pin("ST-201")
    same_group = staff_doc(repos, "ST-208")["id"]
    other_group = staff_doc(repos, "ST-305")["id"]
    response = client.put(f"/api/staff/{same_group}/pin", json={"pin": pin})
    assert outcome(response) == (409, {"detail": "PIN not available"})
    assert client.put(f"/api/staff/{other_group}/pin", json={"pin": pin}).status_code == 204


def test_set_pin_stores_a_hash(client, repos):
    pin = random_pin()
    member = staff_doc(repos, "ST-104")
    response = client.put(f"/api/staff/{member['id']}/pin", json={"pin": pin})
    assert (response.status_code, response.content) == (204, b"")
    assert member["pinHash"].startswith("$argon2")
    assert pin not in member["pinHash"]
    assert login(client, pin, "ST-104").status_code == 200


def test_set_pin_for_unknown_staff(client):
    response = client.put("/api/staff/unknown-id/pin", json={"pin": random_pin()})
    assert outcome(response) == (404, {"detail": "Not found"})


def test_pin_reset_ends_existing_sessions(client, make_client, sign_in, repos):
    other = make_client()
    old = sign_in(other, "F-012")
    assert other.get("/api/auth/me", headers=old).status_code == 200
    member = staff_doc(repos, "F-012")
    new_pin = random_pin()
    client.put(f"/api/staff/{member['id']}/pin", json={"pin": new_pin})
    response = other.get("/api/auth/me", headers=old)
    assert outcome(response) == (401, {"detail": "Not authenticated"})
    token = login(other, new_pin, "F-012").json()["token"]
    assert other.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 200
    # Nobody else is signed out.
    assert client.get("/api/auth/me").status_code == 200


def test_nothing_secret_in_responses_or_logs(anonymous, sign_in, give_pin, repos, caplog):
    caplog.set_level(logging.DEBUG)
    headers = sign_in(anonymous, "S-001")
    token = headers["Authorization"].split()[1]
    pin = give_pin("F-012")
    member = staff_doc(repos, "F-012")
    responses = [
        login(anonymous, pin, "F-012"),
        login(anonymous, other_pin(pin), "F-012"),
        login(anonymous, pin + "x", "F-012"),
        anonymous.put(f"/api/staff/{member['id']}/pin", json={"pin": pin}, headers=headers),
        anonymous.get("/api/staff", headers=headers),
        anonymous.get("/api/auth/me", headers=headers),
    ]
    issued = responses[0].json()["token"]
    bodies = [r.text for r in responses]
    bodies[0] = bodies[0].replace(issued, "")
    seen = "\n".join(bodies) + caplog.text
    hashes = [d["pinHash"] for d in repos.staff.docs if d["pinHash"]]
    assert not re.search(rf"(?<![0-9a-f]){pin}(?![0-9a-f])", seen)
    assert not any(secret in seen for secret in [token, issued, "$argon2", *hashes])


@pytest.fixture
def cli(repos, make_client, monkeypatch):
    """Runs set_pin.py against the in-memory data with scripted input."""
    pin = random_pin()

    def run(app_env, argv, answer="YES"):
        make_client(app_env=app_env)
        answers = {"Employee number: ": "F-012", "New PIN: ": pin}
        monkeypatch.setattr(set_pin, "getpass", answers.__getitem__)
        monkeypatch.setattr("builtins.input", lambda _: answer)
        monkeypatch.setattr(set_pin, "open_repositories", lambda: repos)
        return set_pin.main(argv), pin

    return run


@pytest.mark.parametrize(
    "app_env, argv, answer, code",
    [
        ("development", [], "", 0),
        ("production", [], "YES", 1),
        ("production", ["--force"], "no", 1),
        ("production", ["--force"], "YES", 0),
    ],
)
def test_set_pin_script(cli, repos, capsys, app_env, argv, answer, code):
    result, pin = cli(app_env, argv, answer)
    assert result == code
    assert bool(staff_doc(repos, "F-012")["pinHash"]) == (code == 0)
    assert pin not in capsys.readouterr().out
