from app.repositories.base import Repository


class PlantSettingsRepository(Repository):
    """Single document: id, plantName, timezone (IANA name)."""

    collection_name = "plant_settings"

    async def get(self) -> dict | None:
        return await self._collection.find_one({}, {"_id": 0})
