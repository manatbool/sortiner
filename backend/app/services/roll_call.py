"""Roll call: the foreman declares who is ready to work. Nothing is inferred."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.repositories import Repositories
from app.services.shifts import ScheduleData, ShiftInstance, get_current_shift

PENDING = "PENDING"
MARKED = "ROLL_CALL_MARKED"
CHANGED = "ROLL_CALL_CHANGED"


class NoActiveShift(Exception):
    pass


class UnknownStaff(Exception):
    pass


class ReasonRequired(Exception):
    pass


class AlreadyMarked(Exception):
    pass


def clock() -> datetime:
    return datetime.now(timezone.utc)


def _current_shift(data: ScheduleData, now: datetime) -> ShiftInstance:
    shift = get_current_shift(now, data)
    if shift is None:
        raise NoActiveShift
    return shift


def _shift_key(shift: ShiftInstance) -> dict:
    return {"shiftDate": shift.shiftDate.isoformat(), "shiftId": shift.shiftId}


def _on_roll_call(staff: list[dict]) -> dict[str, dict]:
    # Active staff who belong to a work group; supervisor and foremen have none.
    return {m["id"]: m for m in staff if m["active"] and m.get("group")}


def _view(member: dict, record: dict | None, names: dict, data: ScheduleData) -> dict:
    marked_at = marked_by = None
    if record:
        stored = record["updatedAt"]
        # MongoDB returns naive datetimes that are in UTC.
        utc = stored if stored.tzinfo else stored.replace(tzinfo=timezone.utc)
        marked_at = utc.astimezone(ZoneInfo(data.timezone)).isoformat(timespec="seconds")
        marked_by = names.get(record["updatedBy"])
    return {
        "id": member["id"],
        "displayName": member["name"],
        "role": member["role"],
        "areaIds": member.get("areaIds", []),
        "status": record["status"].upper() if record else PENDING,
        "markedAt": marked_at,
        "markedBy": marked_by,
    }


async def _records(repos: Repositories, shift: ShiftInstance) -> dict[str, dict]:
    return {r["staffId"]: r for r in await repos.attendance.list_all(**_shift_key(shift))}


async def _full_list(repos: Repositories, data: ScheduleData, shift: ShiftInstance) -> list[dict]:
    staff = await repos.staff.list_all()
    names = {m["id"]: m["name"] for m in staff}
    records = await _records(repos, shift)
    return [_view(m, records.get(i), names, data) for i, m in _on_roll_call(staff).items()]


async def _write_event(repos: Repositories, kind: str, key: dict, record: dict, reason: str | None):
    await repos.events.add(
        {
            "type": kind,
            **key,
            "status": record["status"],
            "reason": reason,
            "actorId": record["updatedBy"],
            "at": record["updatedAt"],
        }
    )


async def list_roll_call(repos: Repositories, data: ScheduleData) -> list[dict]:
    return await _full_list(repos, data, _current_shift(data, clock()))


async def mark(
    repos: Repositories,
    data: ScheduleData,
    staff_id: str,
    status: str,
    reason: str | None,
    actor_id: str,
) -> dict:
    now = clock()
    shift = _current_shift(data, now)
    staff = await repos.staff.list_all()
    member = _on_roll_call(staff).get(staff_id)
    if member is None:
        raise UnknownStaff
    names = {m["id"]: m["name"] for m in staff}
    key = {**_shift_key(shift), "staffId": staff_id}
    current = (await _records(repos, shift)).get(staff_id)
    record = {"status": status.lower(), "updatedAt": now, "updatedBy": actor_id}

    if current is None:
        kind, written = MARKED, await repos.attendance.insert(key, record)
    elif current["status"] == record["status"]:
        return _view(member, current, names, data)
    else:
        if not reason:
            raise ReasonRequired
        kind, written = CHANGED, await repos.attendance.change(key, current["status"], record)
    if not written:
        raise AlreadyMarked
    await _write_event(repos, kind, key, record, reason)
    return _view(member, record, names, data)


async def mark_present(
    repos: Repositories, data: ScheduleData, staff_ids: list[str], actor_id: str
) -> list[dict]:
    now = clock()
    shift = _current_shift(data, now)
    if not set(staff_ids) <= set(_on_roll_call(await repos.staff.list_all())):
        raise UnknownStaff
    marked = await _records(repos, shift)
    record = {"status": "present", "updatedAt": now, "updatedBy": actor_id}
    lost = False
    for staff_id in dict.fromkeys(staff_ids):
        if staff_id in marked:
            continue
        key = {**_shift_key(shift), "staffId": staff_id}
        if await repos.attendance.insert(key, record):
            await _write_event(repos, MARKED, key, record, None)
        else:
            lost = True
    if lost:
        raise AlreadyMarked
    return await _full_list(repos, data, shift)
