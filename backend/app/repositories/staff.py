from app.repositories.base import Repository


class StaffRepository(Repository):
    """id, employeeNo, name, role, group, areaIds, active, pinHash, pinUpdatedAt, createdAt.

    role: a code from the roles collection
    group: LASER | PACKING | FORKLIFT | CRANE, or null for supervisor and foremen
    pinUpdatedAt: epoch seconds of the last PIN change
    """

    collection_name = "staff"
    natural_key = ("employeeNo",)
    # Only the sign-in methods below read the PIN hash.
    projection = {"_id": 0, "pinHash": 0}

    async def credentials_by_employee_no(self, employee_no: str) -> dict | None:
        return await self._collection.find_one({"employeeNo": employee_no}, {"_id": 0})

    async def credentials_by_group(self, group: str) -> list[dict]:
        query = {"group": group, "active": True}
        return await self._collection.find(query, {"_id": 0}).to_list(None)

    async def set_pin_hash(self, staff_id: str, pin_hash: str, updated_at: float) -> None:
        values = {"pinHash": pin_hash, "pinUpdatedAt": updated_at}
        await self._collection.update_one({"id": staff_id}, {"$set": values})
