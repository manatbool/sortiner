from app.repositories.base import Repository


class RolesRepository(Repository):
    """id, code, name, accessType (EMPLOYEE_NO_PIN | PIN_ONLY)."""

    collection_name = "roles"
    natural_key = ("code",)
