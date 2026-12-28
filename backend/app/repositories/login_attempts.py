import math
import time
from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from app.config import get_settings
from app.repositories.base import Repository


def expiry_for(locked_until: float) -> datetime:
    """When a record may be removed: one lockout window from now, never before its lock ends."""
    window_end = time.time() + get_settings().login_lockout_minutes * 60
    return datetime.fromtimestamp(math.ceil(max(window_end, locked_until)), timezone.utc)


class LoginAttemptsRepository(Repository):
    """_id (sign-in key), attempts [{id, at}], lockedUntil, lockedBy, version, expiresAt.

    Times are epoch seconds, except expiresAt, a UTC datetime used by the TTL index.
    """

    collection_name = "login_attempts"

    async def ensure_indexes(self) -> None:
        await self._collection.create_index("expiresAt", expireAfterSeconds=0)

    async def backfill_expiry(self) -> None:
        missing = {"expiresAt": {"$exists": False}}
        async for record in self._collection.find(missing, {"lockedUntil": 1}):
            expires = expiry_for(record.get("lockedUntil", 0))
            await self._collection.update_one(
                {"_id": record["_id"], **missing}, {"$set": {"expiresAt": expires}}
            )

    async def get(self, key: str) -> dict | None:
        return await self._collection.find_one({"_id": key}, {"_id": 0})

    async def save(self, key: str, state: dict, version: int) -> bool:
        """Writes only if nothing changed since `version` was read (0 means no record yet)."""
        # A write that leaves the lock untouched keeps the expiry already stored.
        if "lockedUntil" in state:
            state = {**state, "expiresAt": expiry_for(state["lockedUntil"])}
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
