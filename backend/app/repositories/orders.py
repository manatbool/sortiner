import uuid

from pymongo.errors import DuplicateKeyError

from app.repositories.base import Repository


class OrdersRepository(Repository):
    """id, orderNo, customer, material, thickness, line, priority, status, packingMode,
    laserId, startedBy, startedAt, finishedBy, finishedAt. Times are UTC datetimes.
    """

    collection_name = "orders"

    async def ensure_indexes(self) -> None:
        # One CUTTING order per laser.
        await self._collection.create_index(
            "laserId", unique=True, partialFilterExpression={"status": "CUTTING"}
        )

    async def insert(self, doc: dict) -> bool:
        """False if the order number (or a busy laser) already exists."""
        try:
            await self._collection.insert_one(
                {"_id": doc["orderNo"], "id": str(uuid.uuid4()), **doc}
            )
        except DuplicateKeyError:
            return False
        return True

    async def move(self, order_id: str, from_status: str, values: dict) -> bool | None:
        """False if the status changed meanwhile, None if the laser is taken."""
        try:
            result = await self._collection.update_one(
                {"id": order_id, "status": from_status}, {"$set": values}
            )
        except DuplicateKeyError:
            return None
        return result.modified_count == 1
