from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.repositories import Repositories
from app.routes.deps import FOREMAN, SUPERVISOR, require_role
from app.routes.shifts import get_repositories, load_schedule
from app.services import roll_call

allowed = require_role(SUPERVISOR, FOREMAN)
router = APIRouter(prefix="/roll-call", dependencies=[Depends(allowed)])

ERRORS = {
    roll_call.NoActiveShift: (409, "No active shift"),
    roll_call.AlreadyMarked: (409, "Already marked"),
    roll_call.UnknownStaff: (404, "Not found"),
    roll_call.ReasonRequired: (422, "Invalid request"),
}


class MarkBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    status: Literal["PRESENT", "ABSENT"]
    reason: str | None = Field(None, min_length=1, max_length=200)


class MarkPresentBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    staffIds: list[str] = Field(min_length=1, max_length=200)


async def respond(action):
    try:
        return await action
    except tuple(ERRORS) as exc:
        status, detail = ERRORS[type(exc)]
        raise HTTPException(status_code=status, detail=detail)


@router.get("")
async def current_roll_call(repos: Repositories = Depends(get_repositories)):
    data = await load_schedule(repos)
    return await respond(roll_call.list_roll_call(repos, data))


@router.put("/{staff_id}")
async def mark_staff(
    staff_id: str,
    body: MarkBody,
    repos: Repositories = Depends(get_repositories),
    actor: dict = Depends(allowed),
):
    data = await load_schedule(repos)
    return await respond(
        roll_call.mark(repos, data, staff_id, body.status, body.reason, actor["id"])
    )


@router.post("/mark-present")
async def mark_all_present(
    body: MarkPresentBody,
    repos: Repositories = Depends(get_repositories),
    actor: dict = Depends(allowed),
):
    data = await load_schedule(repos)
    return await respond(roll_call.mark_present(repos, data, body.staffIds, actor["id"]))
