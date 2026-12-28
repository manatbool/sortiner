from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest

from app.services.shifts import ScheduleData, get_current_shift, next_opening


def plant_time(schedule, value):
    return datetime.fromisoformat(value).replace(tzinfo=ZoneInfo(schedule.timezone))


@pytest.mark.parametrize(
    "at, name, shift_date",
    [
        ("2026-12-15T10:00", "DAY", "2026-12-15"),
        ("2026-12-15T16:00", "AFTERNOON", "2026-12-15"),
        ("2026-12-18T22:59", "AFTERNOON", "2026-12-18"),
        ("2026-12-15T23:30", "NIGHT", "2026-12-16"),
        ("2026-12-16T02:00", "NIGHT", "2026-12-16"),
        ("2026-12-18T06:00", "NIGHT", "2026-12-18"),
    ],
)
def test_active_shift(schedule, at, name, shift_date):
    shift = get_current_shift(plant_time(schedule, at), schedule)
    assert (shift.name, shift.shiftDate) == (name, date.fromisoformat(shift_date))


def test_monday_night_starts_at_one(schedule):
    shift = get_current_shift(plant_time(schedule, "2026-12-14T01:30"), schedule)
    assert shift.name == "NIGHT"
    assert shift.startDateTime == plant_time(schedule, "2026-12-14T01:00")
    assert shift.endDateTime == plant_time(schedule, "2026-12-14T07:00")
    assert shift.shiftDate == date(2026, 12, 14)


@pytest.mark.parametrize(
    "at, opening",
    [
        ("2026-12-14T00:30", "2026-12-14T01:00"),
        ("2026-12-18T23:30", "2026-12-21T01:00"),
        ("2026-12-19T12:00", "2026-12-21T01:00"),
        ("2026-12-20T22:39", "2026-12-21T01:00"),
        # Holiday: the night shift starting Monday 23:00 is excluded too.
        ("2027-01-04T10:00", "2027-01-05T07:00"),
    ],
)
def test_plant_closed(schedule, at, opening):
    now = plant_time(schedule, at)
    assert get_current_shift(now, schedule) is None
    assert next_opening(now, schedule) == plant_time(schedule, opening)


def test_next_opening_across_the_march_dst_change(schedule):
    saturday = plant_time(schedule, "2027-03-13T12:00")
    assert saturday.isoformat().endswith("-05:00")
    assert next_opening(saturday, schedule).isoformat() == "2027-03-15T01:00:00-04:00"


def test_night_over_the_skipped_hour_lasts_seven_hours():
    data = ScheduleData(
        timezone="America/New_York",
        templates=[{"id": "n", "name": "NIGHT"}],
        weekly=[{"shiftId": "n", "endWeekday": "SUN", "start": "23:00", "end": "07:00"}],
        exceptions=[],
    )
    shift = get_current_shift(datetime.fromisoformat("2027-03-14T07:30:00+00:00"), data)
    elapsed = shift.endDateTime.astimezone(timezone.utc) - shift.startDateTime.astimezone(timezone.utc)
    assert elapsed == timedelta(hours=7)


def test_input_in_another_timezone_is_converted(schedule):
    now = datetime.fromisoformat("2026-12-15T15:00:00+00:00")  # 10:00 at the plant
    assert get_current_shift(now, schedule).name == "DAY"


def test_naive_datetime_is_rejected(schedule):
    with pytest.raises(ValueError):
        get_current_shift(datetime(2026, 12, 15, 10, 0), schedule)
