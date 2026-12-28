from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from app.repositories import Repositories
from app.routes.deps import FOREMAN, SUPERVISOR, require_role
from app.routes.shifts import get_repositories, load_schedule
from app.services import orders

LASER_OPERATOR = "LASER_OPERATOR"
floor = require_role(LASER_OPERATOR, FOREMAN, SUPERVISOR)
planners = require_role(FOREMAN, SUPERVISOR)

router = APIRouter(prefix="/orders", dependencies=[Depends(floor)])
skid_router = APIRouter(prefix="/skids", dependencies=[Depends(floor)])


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class OrderBody(Body):
    orderNo: str = Field(min_length=1, max_length=40)
    customer: str = Field(min_length=1, max_length=100)
    material: str = Field(min_length=1, max_length=100)
    thickness: float = Field(gt=0, le=200)
    line: Literal["LASER", "PRESS"]
    priority: Literal["LOW", "NORMAL", "HIGH"]


class StartBody(Body):
    laserId: str
    packingMode: Literal["IN_LINE", "TABLE"]


class SkidBody(Body):
    label: str = Field(min_length=1, max_length=40)
    piecesPerPackage: int = Field(ge=1, le=100000)
    container: Literal["SMALL_BOX", "MEDIUM_BOX", "LARGE_BOX", "SKID", "CROSSBLOCKS_ONLY"]
    paper: list[Literal["TOP", "BOTTOM", "FINAL_WRAP"]]
    cornerProtectors: StrictBool
    stretchFilm: StrictBool
    weightClass: Literal["LIGHT", "MEDIUM", "HEAVY"]
    handling: Literal["EASY", "NORMAL", "HARD"]
    skeleton: Literal["NONE", "LIGHT", "HEAVY"]
    needsCrane: StrictBool = False

    @field_validator("paper")
    @classmethod
    def unique_paper(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("Duplicate paper value")
        return value


async def respond(action):
    try:
        return await action
    except orders.OrderError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail)


@router.post("", status_code=201)
async def create_order(
    body: OrderBody,
    repos: Repositories = Depends(get_repositories),
    actor: dict = Depends(planners),
):
    data = await load_schedule(repos)
    return await respond(orders.create_order(repos, data, body.model_dump(), actor["id"]))


@router.get("")
async def list_orders(repos: Repositories = Depends(get_repositories)):
    return await orders.list_orders(repos)


@router.get("/{order_id}")
async def get_order(order_id: str, repos: Repositories = Depends(get_repositories)):
    return await respond(orders.get_order(repos, order_id))


@router.post("/{order_id}/start")
async def start_order(
    order_id: str,
    body: StartBody,
    repos: Repositories = Depends(get_repositories),
    actor: dict = Depends(floor),
):
    data = await load_schedule(repos)
    action = orders.start_order(repos, data, order_id, body.laserId, body.packingMode, actor["id"])
    return await respond(action)


@router.post("/{order_id}/finish")
async def finish_order(
    order_id: str,
    repos: Repositories = Depends(get_repositories),
    actor: dict = Depends(floor),
):
    data = await load_schedule(repos)
    return await respond(orders.finish_order(repos, data, order_id, actor["id"]))


@router.post("/{order_id}/skids", status_code=201)
async def add_skid(
    order_id: str,
    body: SkidBody,
    repos: Repositories = Depends(get_repositories),
    actor: dict = Depends(floor),
):
    data = await load_schedule(repos)
    action = orders.add_skid(repos, data, order_id, body.model_dump(), actor["id"])
    return await respond(action)


@router.get("/{order_id}/skids")
async def list_skids(order_id: str, repos: Repositories = Depends(get_repositories)):
    return await respond(orders.list_skids(repos, order_id))


@skid_router.get("/{skid_id}")
async def get_skid(skid_id: str, repos: Repositories = Depends(get_repositories)):
    return await respond(orders.get_skid(repos, skid_id))
