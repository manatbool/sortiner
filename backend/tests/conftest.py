import asyncio
import importlib
import secrets
import uuid

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.repositories import Repositories
from app.services import auth
from app.services.shifts import ScheduleData
from seed import seed


def _matches(doc, key, value):
    # Like MongoDB, equality on an array field means "contains".
    stored = doc.get(key)
    return value in stored if isinstance(stored, list) else stored == value


class InMemoryRepository:
    def __init__(self):
        self.docs: list[dict] = []

    async def ensure_indexes(self):
        pass

    async def upsert(self, key, values, on_insert=None):
        doc = next((d for d in self.docs if all(d.get(k) == v for k, v in key.items())), None)
        if doc is None:
            doc = {**key, "id": str(uuid.uuid4()), **(on_insert or {})}
            self.docs.append(doc)
        doc.update(values)
        return doc["id"]

    async def count(self):
        return len(self.docs)

    async def get(self):
        return self.docs[0] if self.docs else None

    async def list_all(self, **equals):
        return [d for d in self.docs if all(_matches(d, k, v) for k, v in equals.items())]

    async def get_by_id(self, doc_id):
        return next((d for d in self.docs if d["id"] == doc_id), None)


class InMemoryStaffRepository(InMemoryRepository):
    """Like the real one, ordinary reads never include the PIN hash."""

    async def list_all(self, **equals):
        docs = await super().list_all(**equals)
        return [{k: v for k, v in d.items() if k != "pinHash"} for d in docs]

    async def get_by_id(self, doc_id):
        return next((d for d in await self.list_all() if d["id"] == doc_id), None)

    async def credentials_by_employee_no(self, employee_no):
        return next((dict(d) for d in self.docs if d["employeeNo"] == employee_no), None)

    async def credentials_by_group(self, group):
        return [dict(d) for d in self.docs if d["group"] == group and d["active"]]

    async def set_pin_hash(self, staff_id, pin_hash, updated_at):
        doc = next(d for d in self.docs if d["id"] == staff_id)
        doc.update(pinHash=pin_hash, pinUpdatedAt=updated_at)


class InMemoryAttendance(InMemoryRepository):
    async def insert(self, key, values):
        if await self.list_all(**key):
            return False
        self.docs.append({"id": str(uuid.uuid4()), **key, **values})
        return True

    async def change(self, key, expected_status, values):
        found = await self.list_all(**key, status=expected_status)
        if found:
            found[0].update(values)
        return bool(found)


class InMemoryEvents(InMemoryRepository):
    async def add(self, event):
        self.docs.append({"id": str(uuid.uuid4()), **event})


class InMemoryOrders(InMemoryRepository):
    def _busy(self, doc):
        return doc.get("status") == "CUTTING" and any(
            d is not doc and d.get("laserId") == doc["laserId"] and d["status"] == "CUTTING"
            for d in self.docs
        )

    async def insert(self, doc):
        if await self.list_all(orderNo=doc["orderNo"]) or self._busy(doc):
            return False
        self.docs.append({"id": str(uuid.uuid4()), **doc})
        return True

    async def move(self, order_id, from_status, values):
        found = await self.list_all(id=order_id, status=from_status)
        if not found:
            return False
        if self._busy({**found[0], **values}):
            return None
        found[0].update(values)
        return True


class InMemorySkids(InMemoryRepository):
    async def insert(self, doc):
        if await self.list_all(label=doc["label"]):
            return False
        self.docs.append({"id": str(uuid.uuid4()), **doc})
        return True


class InMemoryLoginAttempts:
    def __init__(self):
        self.records: dict[str, dict] = {}

    async def ensure_indexes(self):
        pass

    async def get(self, key):
        record = self.records.get(key)
        return dict(record) if record else None

    async def save(self, key, state, version):
        if self.records.get(key, {}).get("version", 0) != version:
            return False
        self.records[key] = {**self.records.get(key, {}), **state, "version": version + 1}
        return True

    async def reset(self, key):
        record = self.records[key]
        record.update(attempts=[], lockedUntil=0, lockedBy=None, version=record["version"] + 1)


def random_pin(length=6):
    return "".join(secrets.choice("0123456789") for _ in range(length))


def other_pin(pin):
    return pin[:-1] + str((int(pin[-1]) + 1) % 10)


def staff_doc(repos, employee_no):
    return next(d for d in repos.staff.docs if d["employeeNo"] == employee_no)


@pytest.fixture
def give_pin(repos):
    """Creates a PIN at runtime for a seeded staff member and returns it."""

    def give(employee_no, pin=None):
        pin = pin or random_pin()
        asyncio.run(auth.set_pin(repos, staff_doc(repos, employee_no)["id"], pin))
        return pin

    return give


@pytest.fixture
def sign_in(give_pin):
    """Returns the Authorization header for a seeded staff member."""

    def sign(client, employee_no, group=None):
        identifier = {"terminalGroup": group} if group else {"employeeNo": employee_no}
        body = {**identifier, "pin": give_pin(employee_no)}
        token = client.post("/api/auth/login", json=body).json()["token"]
        return {"Authorization": f"Bearer {token}"}

    return sign


@pytest.fixture
def make_client(repos, monkeypatch):
    """Builds the app with the given settings on top of seeded in-memory data."""
    asyncio.run(seed(repos))
    signing_key = secrets.token_urlsafe(48)

    def make(app_env="development", cors_origins="https://allowed.example", jwt_secret=signing_key):
        env = {
            "MONGO_URL": "unused",
            "DB_NAME": "unused",
            "APP_ENV": app_env,
            "CORS_ORIGINS": cors_origins,
            "JWT_SECRET": jwt_secret,
            "SESSION_TTL_MINUTES": "480",
            "LOGIN_MAX_FAILURES": "5",
            "LOGIN_LOCKOUT_MINUTES": "15",
            "TRUSTED_PROXY_COUNT": "0",
        }
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        get_settings.cache_clear()
        main = importlib.reload(importlib.import_module("app.main"))
        shifts = importlib.import_module("app.routes.shifts")
        main.app.dependency_overrides[shifts.get_repositories] = lambda: repos
        return TestClient(main.app)

    yield make
    get_settings.cache_clear()


@pytest.fixture
def client(make_client, sign_in):
    """A client signed in as the supervisor."""
    signed = make_client()
    signed.headers.update(sign_in(signed, "S-001"))
    return signed


@pytest.fixture
def repos():
    fakes = {name: InMemoryRepository() for name in Repositories.__dataclass_fields__}
    fakes.update(
        staff=InMemoryStaffRepository(),
        login_attempts=InMemoryLoginAttempts(),
        attendance=InMemoryAttendance(),
        events=InMemoryEvents(),
        orders=InMemoryOrders(),
        skids=InMemorySkids(),
    )
    return Repositories(**fakes)


@pytest.fixture
def schedule(repos):
    asyncio.run(seed(repos))
    return ScheduleData(
        timezone=repos.plant_settings.docs[0]["timezone"],
        templates=repos.shift_templates.docs,
        weekly=repos.weekly_schedule.docs,
        exceptions=repos.calendar_exceptions.docs,
    )
