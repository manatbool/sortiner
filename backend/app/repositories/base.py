import uuid


class Repository:
    """Documents carry a UUID string `id`; Mongo's `_id` never leaves this layer."""

    collection_name: str
    natural_key: tuple[str, ...] = ()
    projection: dict = {"_id": 0}

    def __init__(self, db):
        self._collection = db[self.collection_name]

    async def ensure_indexes(self) -> None:
        if self.natural_key:
            await self._collection.create_index([(f, 1) for f in self.natural_key], unique=True)

    async def upsert(self, key: dict, values: dict, on_insert: dict | None = None) -> str:
        update = {"$setOnInsert": {"id": str(uuid.uuid4()), **(on_insert or {})}}
        if values:
            update["$set"] = values
        await self._collection.update_one(key, update, upsert=True)
        doc = await self._collection.find_one(key, {"_id": 0, "id": 1})
        return doc["id"]

    async def list_all(self, **equals) -> list[dict]:
        return await self._collection.find(equals, self.projection).to_list(None)

    async def get_by_id(self, doc_id: str) -> dict | None:
        return await self._collection.find_one({"id": doc_id}, self.projection)

    async def count(self) -> int:
        return await self._collection.count_documents({})
