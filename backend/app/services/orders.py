"""Orders, skids and laser capture. Who did what and when is stored, not returned."""

from datetime import datetime, timezone

from app.repositories import Repositories
from app.services.shifts import ScheduleData, get_current_shift

WAITING, CUTTING, CUT_DONE = "WAITING", "CUTTING", "CUT_DONE"
ORDER_FIELDS = (
    "id", "orderNo", "customer", "material", "thickness", "line", "priority",
    "status", "packingMode", "laserId",
)
SKID_FIELDS = (
    "id", "orderId", "label", "piecesPerPackage", "container", "paper", "cornerProtectors",
    "stretchFilm", "weightClass", "handling", "skeleton", "needsCrane", "status",
)


class OrderError(Exception):
    status, detail = 409, ""


class NotFound(OrderError):
    status, detail = 404, "Not found"


class Invalid(OrderError):
    status, detail = 422, "Invalid request"


class DuplicateOrder(OrderError):
    detail = "Order number already exists"


class DuplicateLabel(OrderError):
    detail = "Label already exists"


class NotLaserOrder(OrderError):
    detail = "Not a laser order"


class AlreadyStarted(OrderError):
    detail = "Order already started"


class LaserBusy(OrderError):
    detail = "Laser busy"


class NotCutting(OrderError):
    detail = "Order is not cutting"


class NotStarted(OrderError):
    detail = "Order not started"


def clock() -> datetime:
    return datetime.now(timezone.utc)


def _order_view(order: dict) -> dict:
    return {field: order.get(field) for field in ORDER_FIELDS}


def _skid_view(skid: dict, order: dict) -> dict:
    return {**{f: skid[f] for f in SKID_FIELDS}, "packingMode": order["packingMode"]}


async def _find(repos: Repositories, order_id: str) -> dict:
    order = await repos.orders.get_by_id(order_id)
    if order is None:
        raise NotFound
    return order


async def _event(repos, data: ScheduleData, kind: str, actor_id: str, now: datetime, **ids):
    shift = get_current_shift(now, data)
    await repos.events.add(
        {
            "type": kind,
            **ids,
            "actorId": actor_id,
            "at": now,
            "shiftDate": shift.shiftDate.isoformat() if shift else None,
            "shiftId": shift.shiftId if shift else None,
            "outsideShift": shift is None,
        }
    )


async def list_orders(repos: Repositories) -> list[dict]:
    return [_order_view(o) for o in await repos.orders.list_all()]


async def get_order(repos: Repositories, order_id: str) -> dict:
    return _order_view(await _find(repos, order_id))


async def create_order(repos, data: ScheduleData, values: dict, actor_id: str) -> dict:
    if not await repos.orders.insert({**values, "status": WAITING}):
        raise DuplicateOrder
    [order] = await repos.orders.list_all(orderNo=values["orderNo"])
    await _event(repos, data, "ORDER_CREATED", actor_id, clock(), orderId=order["id"])
    return _order_view(order)


async def start_order(
    repos, data: ScheduleData, order_id: str, laser_id: str, packing_mode: str, actor_id: str
) -> dict:
    order = await _find(repos, order_id)
    laser = await repos.areas.get_by_id(laser_id)
    if not laser or laser["type"] != "LASER" or not laser["active"]:
        raise Invalid
    if order["line"] != "LASER":
        raise NotLaserOrder
    if order["status"] != WAITING:
        raise AlreadyStarted
    if await repos.orders.list_all(laserId=laser_id, status=CUTTING):
        raise LaserBusy
    now = clock()
    values = {
        "status": CUTTING,
        "laserId": laser_id,
        "packingMode": packing_mode,
        "startedBy": actor_id,
        "startedAt": now,
    }
    moved = await repos.orders.move(order_id, WAITING, values)
    if moved is None:
        raise LaserBusy
    if not moved:
        raise AlreadyStarted
    ids = {"orderId": order_id, "laserId": laser_id}
    await _event(repos, data, "ORDER_STARTED", actor_id, now, **ids)
    return _order_view({**order, **values})


async def finish_order(repos, data: ScheduleData, order_id: str, actor_id: str) -> dict:
    order = await _find(repos, order_id)
    now = clock()
    values = {"status": CUT_DONE, "finishedBy": actor_id, "finishedAt": now}
    if order["status"] != CUTTING or not await repos.orders.move(order_id, CUTTING, values):
        raise NotCutting
    ids = {"orderId": order_id, "laserId": order["laserId"]}
    await _event(repos, data, "ORDER_FINISHED", actor_id, now, **ids)
    return _order_view({**order, **values})


async def add_skid(repos, data: ScheduleData, order_id: str, values: dict, actor_id: str) -> dict:
    order = await _find(repos, order_id)
    if order["status"] not in (CUTTING, CUT_DONE):
        raise NotStarted
    if values["needsCrane"] and order["packingMode"] != "TABLE":
        raise Invalid
    doc = {**values, "orderId": order_id, "status": "CAPTURED"}
    if not await repos.skids.insert(doc):
        raise DuplicateLabel
    [skid] = await repos.skids.list_all(label=values["label"])
    ids = {"orderId": order_id, "skidId": skid["id"]}
    await _event(repos, data, "SKID_CAPTURED", actor_id, clock(), **ids)
    return _skid_view(skid, order)


async def list_skids(repos: Repositories, order_id: str) -> list[dict]:
    order = await _find(repos, order_id)
    return [_skid_view(s, order) for s in await repos.skids.list_all(orderId=order_id)]


async def get_skid(repos: Repositories, skid_id: str) -> dict:
    skid = await repos.skids.get_by_id(skid_id)
    if skid is None:
        raise NotFound
    return _skid_view(skid, await _find(repos, skid["orderId"]))


async def laser_status(repos: Repositories) -> list[dict]:
    cutting = {o["laserId"]: o for o in await repos.orders.list_all(status=CUTTING)}
    names = {m["id"]: m["name"] for m in await repos.staff.list_all()}
    result = []
    for laser in await repos.areas.list_all(type="LASER", active=True):
        order = cutting.get(laser["id"])
        result.append(
            {
                "laserId": laser["id"],
                "code": laser["code"],
                "name": laser["name"],
                "order": order
                and {k: order[k] for k in ("id", "orderNo", "priority", "packingMode")},
                "operator": names.get(order["startedBy"]) if order else None,
            }
        )
    return result
