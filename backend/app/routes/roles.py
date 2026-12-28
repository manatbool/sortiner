from fastapi import APIRouter, Depends

from app.repositories import Repositories
from app.routes.shifts import get_repositories
from app.services import directory

router = APIRouter(prefix="/roles")


@router.get("")
async def roles(repos: Repositories = Depends(get_repositories)):
    return await directory.list_roles(repos)
