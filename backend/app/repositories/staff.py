from app.repositories.base import Repository


class StaffRepository(Repository):
    """id, employeeNo, name, role, group, areaIds, active, pinHash, createdAt.

    role: a code from the roles collection
    group: LASER | PACKING | FORKLIFT | CRANE, or null for supervisor and foremen
    """

    collection_name = "staff"
    natural_key = ("employeeNo",)
    # The PIN hash is never read back.
    projection = {"_id": 0, "pinHash": 0}
