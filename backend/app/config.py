import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


@dataclass(frozen=True)
class Settings:
    mongo_url: str
    db_name: str
    app_env: str
    cors_origins: tuple[str, ...]
    jwt_secret: str
    session_ttl_minutes: int
    login_max_failures: int
    login_lockout_minutes: int
    trusted_proxy_count: int

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    origins = os.environ["CORS_ORIGINS"].split(",")
    return Settings(
        mongo_url=os.environ["MONGO_URL"],
        db_name=os.environ["DB_NAME"],
        app_env=os.environ["APP_ENV"].strip().lower(),
        cors_origins=tuple(o.strip() for o in origins if o.strip()),
        jwt_secret=os.environ.get("JWT_SECRET", ""),
        session_ttl_minutes=int(os.environ.get("SESSION_TTL_MINUTES") or 480),
        login_max_failures=int(os.environ.get("LOGIN_MAX_FAILURES") or 5),
        login_lockout_minutes=int(os.environ.get("LOGIN_LOCKOUT_MINUTES") or 15),
        trusted_proxy_count=int(os.environ.get("TRUSTED_PROXY_COUNT") or 0),
    )
