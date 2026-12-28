import asyncio
import uuid

import pytest

from app.repositories import Repositories
from app.services.shifts import ScheduleData
from seed import seed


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
