from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from app.repositories import Repositories
from app.routes.deps import FOREMAN, SUPERVISOR, require_role
from app.routes.shifts import get_repositories
from app.services import auth, directory

router = APIRouter(prefix="/staff", dependencies=[Depends(require_role(SUPERVISOR, FOREMAN))])


class PinBody(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    pin: str = Field(pattern=auth.PIN_PATTERN)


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


@router.put(
    "/{staff_id}/pin",
    status_code=204,
    dependencies=[Depends(require_role(SUPERVISOR))],
)
async def set_staff_pin(
    staff_id: str, body: PinBody, repos: Repositories = Depends(get_repositories)
):
    try:
        await auth.set_pin(repos, staff_id, body.pin)
    except auth.UnknownStaff:
        raise HTTPException(status_code=404, detail="Not found")
    except auth.DuplicatePin:
        raise HTTPException(status_code=409, detail="PIN not available")
    return Response(status_code=204)
