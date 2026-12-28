from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings, get_settings
from app.repositories import Repositories
from app.routes.shifts import get_repositories
from app.services import auth

SUPERVISOR = "SUPERVISOR"
FOREMAN = "FOREMAN"
bearer = HTTPBearer(auto_error=False)


async def signed_in(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    repos: Repositories = Depends(get_repositories),
    settings: Settings = Depends(get_settings),
) -> dict:
    try:
        if credentials is None:
            raise auth.NotAuthenticated
        return await auth.authenticate(repos, settings, credentials.credentials)
    except auth.NotAuthenticated:
        raise HTTPException(status_code=401, detail="Not authenticated")


def require_role(*roles: str):
    async def check(member: dict = Depends(signed_in)) -> dict:
        if member["role"] not in roles:
            raise HTTPException(status_code=403, detail="Forbidden")
        return member

    return check
