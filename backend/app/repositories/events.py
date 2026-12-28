import uuid

from app.repositories.base import Repository


class EventsRepository(Repository):
    """Append-only log: id, type, staffId, status, reason, actorId, at (UTC), shiftDate, shiftId."""

    collection_name = "events"

    async def add(self, event: dict) -> None:
        await self._collection.insert_one({"id": str(uuid.uuid4()), **event})
