from pymongo.errors import DuplicateKeyError

from app.repositories.base import Repository


class LoginAttemptsRepository(Repository):
    """_id (sign-in key), attempts [{id, at}], lockedUntil, lockedBy, version. Times are epoch seconds."""

    collection_name = "login_attempts"

    async def get(self, key: str) -> dict | None:
        return await self._collection.find_one({"_id": key}, {"_id": 0})

    async def save(self, key: str, state: dict, version: int) -> bool:
        """Writes only if nothing changed since `version` was read (0 means no record yet)."""
        if version == 0:
            try:
                await self._collection.insert_one({"_id": key, **state, "version": 1})
            except DuplicateKeyError:
                return False
            return True
        result = await self._collection.update_one(
            {"_id": key, "version": version}, {"$set": {**state, "version": version + 1}}
        )
        return result.modified_count == 1

    async def reset(self, key: str) -> None:
        cleared = {"attempts": [], "lockedUntil": 0, "lockedBy": None}
        await self._collection.update_one({"_id": key}, {"$set": cleared, "$inc": {"version": 1}})
