from app.repositories.base import Repository


class CalendarExceptionsRepository(Repository):
    """id, date ("YYYY-MM-DD"), mode ("closed" | "custom"), note."""

    collection_name = "calendar_exceptions"
    natural_key = ("date",)
