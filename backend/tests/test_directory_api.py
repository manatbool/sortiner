import json

import pytest

from app.repositories.staff import StaffRepository

STAFF_KEYS = {"id", "displayName", "role", "areaIds", "active"}
FORBIDDEN = ("pin", "pinhash", "token", "password", "employeeno")


def keys_in(payload):
    if isinstance(payload, dict):
        return {k.lower() for k in payload} | {k for v in payload.values() for k in keys_in(v)}
    if isinstance(payload, list):
        return {k for item in payload for k in keys_in(item)}
    return set()


def area_id(repos, code):
    return next(a["id"] for a in repos.areas.docs if a["code"] == code)


def names(response):
    return {member["displayName"] for member in response.json()}


def test_areas(client):
    areas = client.get("/api/areas").json()
    assert len(areas) == 15
    assert all(set(a) == {"id", "code", "name", "type", "active"} for a in areas)


@pytest.mark.parametrize(
    "area_type, count",
    [("LASER", 8), ("PRESS_SMALL", 4), ("PRESS_LARGE", 1), ("PACKING_TABLE", 2)],
)
def test_areas_by_type(client, area_type, count):
    areas = client.get("/api/areas", params={"type": area_type}).json()
    assert len(areas) == count
    assert {a["type"] for a in areas} == {area_type}


def test_roles_and_access_types(client):
    roles = client.get("/api/roles").json()
    assert all(set(r) == {"id", "code", "name", "accessType"} for r in roles)
    assert {r["code"]: r["accessType"] for r in roles} == {
        "SUPERVISOR": "EMPLOYEE_NO_PIN",
        "FOREMAN": "EMPLOYEE_NO_PIN",
        "LASER_OPERATOR": "EMPLOYEE_NO_PIN",
        "PACKER": "PIN_ONLY",
        "FORKLIFT_OPERATOR": "PIN_ONLY",
        "CRANE_OPERATOR": "PIN_ONLY",
    }


def test_staff(client):
    staff = client.get("/api/staff").json()
    assert len(staff) == 16
    assert all(set(member) == STAFF_KEYS for member in staff)


def test_staff_by_role(client):
    staff = client.get("/api/staff", params={"role": "FOREMAN"})
    assert names(staff) == {"Tomas Herrera", "Ingrid Vestergaard"}


def test_staff_by_area(client, repos):
    staff = client.get("/api/staff", params={"areaId": area_id(repos, "PK1")})
    assert names(staff) == {"Elena Morales", "Samuel Okafor", "Lucia Benitez"}


def test_both_filters_must_match(client, repos):
    params = {"role": "PACKER", "areaId": area_id(repos, "L1")}
    assert client.get("/api/staff", params=params).json() == []


def test_one_staff_member(client):
    first = client.get("/api/staff").json()[0]
    assert client.get(f"/api/staff/{first['id']}").json() == first


def test_unknown_staff_id(client):
    response = client.get("/api/staff/unknown-id")
    assert (response.status_code, response.json()) == (404, {"detail": "Not found"})


def test_staff_responses_have_no_credentials(client, repos):
    for doc in repos.staff.docs:
        doc.update(pinHash="stored-hash", token="stored-token", password="stored-password")
    listing = client.get("/api/staff").json()
    one = client.get(f"/api/staff/{listing[0]['id']}").json()
    for payload in (listing, one):
        assert not keys_in(payload) & set(FORBIDDEN)
        assert "stored-" not in json.dumps(payload)


def test_pin_hash_is_never_read_from_the_database():
    assert StaffRepository.projection["pinHash"] == 0


@pytest.mark.parametrize(
    "path",
    [
        "/api/areas?type=UNKNOWN",
        "/api/areas?type=",
        "/api/staff?role=UNKNOWN",
        "/api/staff?areaId=unknown-id",
    ],
)
def test_invalid_filter(client, path):
    response = client.get(path)
    assert (response.status_code, response.json()) == (422, {"detail": "Invalid request"})


def test_output_follows_the_data(client, repos):
    repos.areas.docs.append(
        {"id": "new-area", "code": "W1", "name": "Welding 1", "type": "WELDING", "active": True}
    )
    repos.roles.docs.append(
        {"id": "new-role", "code": "WELDER", "name": "Welder", "accessType": "PIN_ONLY"}
    )
    assert len(client.get("/api/areas", params={"type": "WELDING"}).json()) == 1
    assert client.get("/api/staff", params={"role": "WELDER"}).json() == []
    assert len(client.get("/api/roles").json()) == 7
