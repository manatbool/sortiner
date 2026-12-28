from app.repositories.base import Repository


class WeeklyScheduleRepository(Repository):
    """id, shiftId, endWeekday (MON..FRI, the day the shift ENDS), start, end."""

    collection_name = "weekly_schedule"
    natural_key = ("shiftId", "endWeekday")
