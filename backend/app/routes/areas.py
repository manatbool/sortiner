from fastapi import APIRouter, Depends, Query

from app.repositories import Repositories
from app.routes.deps import signed_in
from app.routes.shifts import get_repositories
from app.services import directory

router = APIRouter(prefix="/areas", dependencies=[Depends(signed_in)])


@router.get("")
async def areas(
    area_type: str | None = Query(None, alias="type"),
    repos: Repositories = Depends(get_repositories),
):
    return await directory.list_areas(repos, area_type)
