"""Pure shift logic: all hours and weekdays come from the schedule data passed in."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

WEEKDAY_CODES = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
NEXT_OPENING_LOOKAHEAD_DAYS = 370


@dataclass(frozen=True)
class ScheduleData:
    timezone: str
    templates: list[dict]
    weekly: list[dict]
    exceptions: list[dict]


@dataclass(frozen=True)
class ShiftInstance:
    shiftId: str
    name: str
    startDateTime: datetime
    endDateTime: datetime
    shiftDate: date


def _instances_ending_on(day: date, data: ScheduleData) -> Iterator[ShiftInstance]:
    tz = ZoneInfo(data.timezone)
    names = {t["id"]: t["name"] for t in data.templates}
    closed = {date.fromisoformat(e["date"]) for e in data.exceptions if e["mode"] == "closed"}
    for row in data.weekly:
        if row["endWeekday"] != WEEKDAY_CODES[day.weekday()] or row["shiftId"] not in names:
            continue
        start, end = time.fromisoformat(row["start"]), time.fromisoformat(row["end"])
        start_day = day - timedelta(days=1) if start >= end else day
        if day in closed or start_day in closed:
            continue
        yield ShiftInstance(
            shiftId=row["shiftId"],
            name=names[row["shiftId"]],
            startDateTime=datetime.combine(start_day, start, tz),
            endDateTime=datetime.combine(day, end, tz),
            shiftDate=day,
        )


def _resolve_now(now: datetime, data: ScheduleData) -> tuple[datetime, date]:
    if now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    # Comparing in UTC keeps DST changes correct.
    return now.astimezone(timezone.utc), now.astimezone(ZoneInfo(data.timezone)).date()


def get_current_shift(now: datetime, data: ScheduleData) -> ShiftInstance | None:
    instant, today = _resolve_now(now, data)
    active = [
        shift
        for day in (today, today + timedelta(days=1))
        for shift in _instances_ending_on(day, data)
        if shift.startDateTime <= instant < shift.endDateTime
    ]
    return max(active, key=lambda s: s.startDateTime, default=None)


def next_opening(now: datetime, data: ScheduleData) -> datetime | None:
    instant, today = _resolve_now(now, data)
    best = None
    for offset in range(NEXT_OPENING_LOOKAHEAD_DAYS):
        day = today + timedelta(days=offset)
        if best and day > best.date() + timedelta(days=1):
            break
        for shift in _instances_ending_on(day, data):
            if shift.startDateTime > instant and (best is None or shift.startDateTime < best):
                best = shift.startDateTime
    return best
