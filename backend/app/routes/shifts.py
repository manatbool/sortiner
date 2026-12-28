from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException

from app.config import Settings, get_settings
from app.db import get_database
from app.repositories import Repositories
from app.services.shifts import ScheduleData, get_current_shift, next_opening

router = APIRouter(prefix="/shifts")


def get_repositories() -> Repositories:
    return Repositories.from_db(get_database())


async def load_schedule(repos: Repositories) -> ScheduleData:
    plant = await repos.plant_settings.get()
    if plant is None:
        raise HTTPException(status_code=503, detail="Service unavailable")
    return ScheduleData(
        timezone=plant["timezone"],
        templates=await repos.shift_templates.list_all(),
        weekly=await repos.weekly_schedule.list_all(),
        exceptions=await repos.calendar_exceptions.list_all(),
    )


def resolve_clock(at: str | None, settings: Settings, tz: ZoneInfo) -> datetime:
    if not at or not settings.is_development:
        return datetime.now(timezone.utc).astimezone(tz)
    try:
        parsed = datetime.fromisoformat(at)
        # A value without an offset means plant local time.
        return (parsed if parsed.utcoffset() is not None else parsed.replace(tzinfo=tz)).astimezone(tz)
    except (ValueError, OverflowError):
        raise HTTPException(status_code=422, detail="Invalid request")


@router.get("/current")
async def current_shift(
    at: str | None = None,
    repos: Repositories = Depends(get_repositories),
    settings: Settings = Depends(get_settings),
):
    data = await load_schedule(repos)
    now = resolve_clock(at, settings, ZoneInfo(data.timezone))
    shift = get_current_shift(now, data)
    opening = None if shift else next_opening(now, data)
    return {
        "shift": shift
        and {
            "shiftId": shift.shiftId,
            "name": shift.name,
            "start": shift.startDateTime.isoformat(),
            "end": shift.endDateTime.isoformat(),
            "shiftDate": shift.shiftDate.isoformat(),
        },
        "nextOpening": opening and opening.isoformat(),
        "plantTimezone": data.timezone,
        "serverTime": now.isoformat(timespec="seconds"),
    }
