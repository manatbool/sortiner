from fastapi import APIRouter, Depends, HTTPException, Query

from app.repositories import Repositories
from app.routes.shifts import get_repositories
from app.services import directory

router = APIRouter(prefix="/staff")


@router.get("")
async def staff_list(
    role: str | None = None,
    area_id: str | None = Query(None, alias="areaId"),
    repos: Repositories = Depends(get_repositories),
):
    return await directory.list_staff(repos, role, area_id)


@router.get("/{staff_id}")
async def staff_member(staff_id: str, repos: Repositories = Depends(get_repositories)):
    member = await directory.get_staff(repos, staff_id)
    if member is None:
        raise HTTPException(status_code=404, detail="Not found")
    return member
