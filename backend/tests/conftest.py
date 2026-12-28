import asyncio
import importlib
import uuid

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.repositories import Repositories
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


@pytest.fixture
def make_client(repos, monkeypatch):
    """Builds the app with the given settings on top of seeded in-memory data."""
    asyncio.run(seed(repos))

    def make(app_env="development", cors_origins="https://allowed.example"):
        env = {
            "MONGO_URL": "unused",
            "DB_NAME": "unused",
            "APP_ENV": app_env,
            "CORS_ORIGINS": cors_origins,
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
def client(make_client):
    return make_client()


@pytest.fixture
def repos():
    return Repositories(**{name: InMemoryRepository() for name in Repositories.__dataclass_fields__})


@pytest.fixture
def schedule(repos):
    asyncio.run(seed(repos))
    return ScheduleData(
        timezone=repos.plant_settings.docs[0]["timezone"],
        templates=repos.shift_templates.docs,
        weekly=repos.weekly_schedule.docs,
        exceptions=repos.calendar_exceptions.docs,
    )
