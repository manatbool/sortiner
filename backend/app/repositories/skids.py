import uuid

from pymongo.errors import DuplicateKeyError

from app.repositories.base import Repository


class SkidsRepository(Repository):
    """id, orderId, label, piecesPerPackage, container, paper, cornerProtectors, stretchFilm,
    weightClass, handling, skeleton, needsCrane, status.
    """

    collection_name = "skids"

    async def insert(self, doc: dict) -> bool:
        """False if the label already exists."""
        try:
            await self._collection.insert_one(
                {"_id": doc["label"], "id": str(uuid.uuid4()), **doc}
            )
        except DuplicateKeyError:
            return False
        return True
