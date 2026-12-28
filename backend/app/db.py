from motor.motor_asyncio import AsyncIOMotorClient

from app.config import get_settings

_client: AsyncIOMotorClient | None = None


def get_database():
    global _client
    settings = get_settings()
    if _client is None:
        _client = AsyncIOMotorClient(settings.mongo_url, serverSelectionTimeoutMS=5000)
    return _client[settings.db_name]


def close_database() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None
