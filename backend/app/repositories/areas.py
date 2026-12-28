from app.repositories.base import Repository


class AreasRepository(Repository):
    """id, code, name, type (LASER | PRESS_SMALL | PRESS_LARGE | PACKING_TABLE), active."""

    collection_name = "areas"
    natural_key = ("code",)
