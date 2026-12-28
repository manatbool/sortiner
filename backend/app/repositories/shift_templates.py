from app.repositories.base import Repository


class ShiftTemplatesRepository(Repository):
    """id, name, start ("HH:MM"), end ("HH:MM"), crossesMidnight."""

    collection_name = "shift_templates"
    natural_key = ("name",)
