import uuid

from pymongo.errors import DuplicateKeyError

from app.repositories.base import Repository


class AttendanceRepository(Repository):
    """One mark per person per shift. No record means pending.

    Unique key: shiftDate ("YYYY-MM-DD") + shiftId + staffId
    Fields: id, shiftDate, shiftId, staffId,
            status ("present" | "pending" | "absent"),
            updatedAt (UTC datetime), updatedBy (staff id)
    """

    collection_name = "attendance"
    natural_key = ("shiftDate", "shiftId", "staffId")

    async def insert(self, key: dict, values: dict) -> bool:
        """False if someone else marked first."""
        # The composite _id keeps marks unique even if index creation failed.
        composite = "|".join(key[field] for field in self.natural_key)
        try:
            await self._collection.insert_one(
                {"_id": composite, "id": str(uuid.uuid4()), **key, **values}
            )
        except DuplicateKeyError:
            return False
        return True

    async def change(self, key: dict, expected_status: str, values: dict) -> bool:
        """False if the status is no longer the one the caller read."""
        result = await self._collection.update_one(
            {**key, "status": expected_status}, {"$set": values}
        )
        return result.modified_count == 1
