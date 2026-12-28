"""Read-only areas, roles and staff. Only the listed fields ever leave this module."""

from app.repositories import Repositories

AREA_FIELDS = ("id", "code", "name", "type", "active")
ROLE_FIELDS = ("id", "code", "name", "accessType")


class InvalidFilter(ValueError):
    pass


def _pick(doc: dict, fields: tuple[str, ...]) -> dict:
    return {field: doc[field] for field in fields}


def _staff_view(doc: dict) -> dict:
    return {
        "id": doc["id"],
        "displayName": doc["name"],
        "role": doc["role"],
        "areaIds": doc.get("areaIds", []),
        "active": doc["active"],
    }


async def list_areas(repos: Repositories, area_type: str | None) -> list[dict]:
    filters = {} if area_type is None else {"type": area_type}
    areas = await repos.areas.list_all(**filters)
    # A type is valid only if some area has it.
    if filters and not areas:
        raise InvalidFilter
    return [_pick(area, AREA_FIELDS) for area in areas]


async def list_roles(repos: Repositories) -> list[dict]:
    return [_pick(role, ROLE_FIELDS) for role in await repos.roles.list_all()]


async def list_staff(repos: Repositories, role: str | None, area_id: str | None) -> list[dict]:
    filters = {}
    if role is not None:
        if not await repos.roles.list_all(code=role):
            raise InvalidFilter
        filters["role"] = role
    if area_id is not None:
        if not await repos.areas.get_by_id(area_id):
            raise InvalidFilter
        filters["areaIds"] = area_id
    return [_staff_view(doc) for doc in await repos.staff.list_all(**filters)]


async def get_staff(repos: Repositories, staff_id: str) -> dict | None:
    doc = await repos.staff.get_by_id(staff_id)
    return doc and _staff_view(doc)
