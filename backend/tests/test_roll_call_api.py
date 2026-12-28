import asyncio
import importlib
import logging
import time
from datetime import datetime, timezone

import pytest
from conftest import staff_doc
from fastapi.testclient import TestClient

from app.repositories.attendance import AttendanceRepository
from app.repositories.login_attempts import LoginAttemptsRepository
from app.services import roll_call

URL = "/api/roll-call"
FIELDS = {"id", "displayName", "role", "areaIds", "status", "markedAt", "markedBy"}
# Tuesday 10:00 in America/New_York
TUESDAY_DAY = datetime(2026, 12, 15, 15, 0, tzinfo=timezone.utc)


@pytest.fixture
def now(monkeypatch):
    value = [TUESDAY_DAY]
    monkeypatch.setattr(roll_call, "clock", lambda: value[0])
    return value


@pytest.fixture
def foreman(make_client, sign_in, now):
    client = make_client()
    client.headers.update(sign_in(client, "F-012"))
    return client


def person(repos, employee_no="ST-201"):
    return staff_doc(repos, employee_no)["id"]


def put(client, staff_id, status, **extra):
    return client.put(f"{URL}/{staff_id}", json={"status": status, **extra})


def outcome(response):
    return response.status_code, response.json()


def bulk(client, *staff_ids):
    return client.post(f"{URL}/mark-present", json={"staffIds": list(staff_ids)})


CALLS = [
    ("GET", URL, None),
    ("PUT", URL + "/x", {"status": "PRESENT"}),
    ("POST", URL + "/mark-present", {"staffIds": ["x"]}),
]


@pytest.mark.parametrize("method, path, body", CALLS)
def test_needs_a_session_and_the_right_role(make_client, sign_in, method, path, body):
    client = make_client()
    assert client.request(method, path, json=body).status_code == 401
    for employee_no, group in (("ST-104", None), ("ST-201", "PACKING")):
        headers = sign_in(client, employee_no, group)
        response = client.request(method, path, json=body, headers=headers)
        assert outcome(response) == (403, {"detail": "Forbidden"})


def test_everyone_starts_pending(foreman):
    people = foreman.get(URL).json()
    assert len(people) == 13
    assert all(set(p) == FIELDS for p in people)
    assert {(p["status"], p["markedAt"], p["markedBy"]) for p in people} == {("PENDING", None, None)}
    assert not {p["role"] for p in people} & {"SUPERVISOR", "FOREMAN"}


def test_supervisor_can_read(make_client, sign_in, now):
    client = make_client()
    assert client.get(URL, headers=sign_in(client, "S-001")).status_code == 200


def test_mark_present_and_event(foreman, repos):
    response = put(foreman, person(repos), "PRESENT")
    assert response.status_code == 200
    assert response.json()["status"] == "PRESENT"
    assert response.json()["markedAt"] == "2026-12-15T10:00:00-05:00"
    assert response.json()["markedBy"] == "Tomas Herrera"
    [event] = repos.events.docs
    assert {k: v for k, v in event.items() if k != "id"} == {
        "type": "ROLL_CALL_MARKED",
        "staffId": person(repos),
        "status": "present",
        "reason": None,
        "actorId": person(repos, "F-012"),
        "at": TUESDAY_DAY,
        "shiftDate": "2026-12-15",
        "shiftId": next(t["id"] for t in repos.shift_templates.docs if t["name"] == "DAY"),
    }


def test_change_needs_a_reason(foreman, repos):
    put(foreman, person(repos), "PRESENT")
    refused = put(foreman, person(repos), "ABSENT")
    assert outcome(refused) == (422, {"detail": "Invalid request"})
    assert len(repos.events.docs) == 1
    changed = put(foreman, person(repos), "ABSENT", reason="Left early")
    assert changed.json()["status"] == "ABSENT"
    event = repos.events.docs[-1]
    assert (event["type"], event["reason"]) == ("ROLL_CALL_CHANGED", "Left early")


def test_same_status_changes_nothing(foreman, repos, now):
    first = put(foreman, person(repos), "ABSENT").json()
    now[0] = now[0].replace(hour=16)
    assert put(foreman, person(repos), "ABSENT").json() == first
    assert len(repos.events.docs) == 1


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"status": "PENDING"},
        {"status": "PRESENT", "reason": "   "},
        {"status": "PRESENT", "reason": "x" * 201},
        {"status": "PRESENT", "extra": 1},
    ],
)
def test_bad_input(foreman, repos, body):
    response = foreman.put(f"{URL}/{person(repos)}", json=body)
    assert outcome(response) == (422, {"detail": "Invalid request"})


@pytest.mark.parametrize("who", ["unknown", "F-018"])
def test_not_on_the_roll_call(foreman, repos, who):
    staff_id = who if who == "unknown" else person(repos, who)
    assert outcome(put(foreman, staff_id, "PRESENT")) == (404, {"detail": "Not found"})


def test_bulk_skips_marked_people(foreman, repos):
    put(foreman, person(repos, "ST-208"), "ABSENT")
    ids = [person(repos), person(repos, "ST-208"), person(repos, "ST-214")]
    people = {p["id"]: p["status"] for p in bulk(foreman, *ids, ids[0]).json()}
    assert [people[i] for i in ids] == ["PRESENT", "ABSENT", "PRESENT"]
    assert len(repos.events.docs) == 3


def test_bulk_with_unknown_id_marks_nobody(foreman, repos):
    assert outcome(bulk(foreman, person(repos), "unknown")) == (404, {"detail": "Not found"})
    assert repos.attendance.docs == [] and repos.events.docs == []
    assert bulk(foreman).status_code == 422


@pytest.mark.parametrize("method, path, body", CALLS)
def test_closed_plant(foreman, now, method, path, body):
    now[0] = datetime(2026, 12, 19, 17, 0, tzinfo=timezone.utc)  # Saturday
    response = foreman.request(method, path, json=body)
    assert outcome(response) == (409, {"detail": "No active shift"})


@pytest.mark.parametrize("stored, sent", [(None, "PRESENT"), ("PRESENT", "ABSENT")])
def test_losing_a_concurrent_write(foreman, repos, monkeypatch, stored, sent):
    if stored:
        put(foreman, person(repos), stored)
    stale = [dict(d) for d in repos.attendance.docs]
    put(foreman, person(repos), "ABSENT", reason="Winner")
    events = len(repos.events.docs)
    real = repos.attendance.list_all
    reads = []

    async def stale_first(**equals):
        reads.append(1)
        return stale if len(reads) == 1 else await real(**equals)

    monkeypatch.setattr(repos.attendance, "list_all", stale_first)
    response = put(foreman, person(repos), sent, reason="Loser")
    assert outcome(response) == (409, {"detail": "Already marked"})
    assert len(repos.events.docs) == events


def test_night_shift_is_recorded_on_the_day_it_ends(foreman, repos, now):
    now[0] = datetime(2026, 12, 16, 4, 30, tzinfo=timezone.utc)  # Tuesday 23:30 at the plant
    put(foreman, person(repos), "PRESENT")
    assert repos.attendance.docs[0]["shiftDate"] == "2026-12-16"
    now[0] = datetime(2026, 12, 16, 7, 0, tzinfo=timezone.utc)  # Wednesday 02:00, same shift
    assert any(p["status"] == "PRESENT" for p in foreman.get(URL).json())


def test_no_sensitive_fields(foreman, repos):
    put(foreman, person(repos), "PRESENT")
    text = foreman.get(URL).text
    for word in ("employeeNo", "ST-201", "pinHash", "$argon2", "group", "duration"):
        assert word not in text


class FakeCollection:
    def __init__(self, docs=()):
        self.docs, self.indexes, self.writes = list(docs), {}, []

    async def create_index(self, keys, **options):
        self.indexes[str(keys)] = options

    async def insert_one(self, doc):
        self.writes.append(doc)

    async def update_one(self, query, update):
        self.writes.append(update["$set"])

    async def find(self, query, projection):
        for doc in self.docs:
            if "expiresAt" not in doc:
                yield doc


def login_repo(docs=()):
    collection = FakeCollection(docs)
    return LoginAttemptsRepository({"login_attempts": collection}), collection


def test_ttl_index_is_created(make_client):
    repo, collection = login_repo()
    asyncio.run(repo.ensure_indexes())
    asyncio.run(repo.ensure_indexes())
    assert collection.indexes == {"expiresAt": {"expireAfterSeconds": 0}}


def test_expiry_is_never_before_the_lock_ends(make_client):
    make_client()
    long_lock = time.time() + 7200
    repo, collection = login_repo([{"_id": "old", "lockedUntil": long_lock}])
    asyncio.run(repo.save("key", {"attempts": [], "lockedUntil": long_lock}, 0))
    asyncio.run(repo.backfill_expiry())
    assert len(collection.writes) == 2
    assert all(w["expiresAt"].timestamp() >= long_lock for w in collection.writes)


def test_backfill_only_touches_records_without_expiry(make_client):
    make_client()
    repo, collection = login_repo([{"_id": "a"}, {"_id": "b", "expiresAt": TUESDAY_DAY}])
    asyncio.run(repo.backfill_expiry())
    [written] = collection.writes
    assert written["expiresAt"].timestamp() >= time.time() + 14 * 60


def test_attendance_key_is_unique_without_the_index():
    collection = FakeCollection()
    repo = AttendanceRepository({"attendance": collection})
    key = {"shiftDate": "2026-12-15", "shiftId": "s", "staffId": "p"}
    asyncio.run(repo.insert(key, {"status": "present"}))
    assert collection.writes[0]["_id"] == "2026-12-15|s|p"


def test_failed_startup_setup_does_not_stop_the_app(make_client, monkeypatch, caplog):
    client = make_client()
    main = importlib.import_module("app.main")

    def unreachable():
        raise RuntimeError("private-connection-detail")

    monkeypatch.setattr(main, "get_database", unreachable)
    with caplog.at_level(logging.ERROR), TestClient(client.app) as running:
        assert running.get("/api/health").status_code == 200
    assert "Database setup step failed: RuntimeError" in caplog.text
    assert "private-connection-detail" not in caplog.text
