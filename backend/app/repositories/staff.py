from app.repositories.base import Repository


class StaffRepository(Repository):
    """id, employeeNo, name, role, group, active, pinHash, createdAt.

    role: SUPERVISOR | FOREMAN | LASER_OPERATOR | PACKER | FORKLIFT_OPERATOR | CRANE_OPERATOR
    group: LASER | PACKING | FORKLIFT | CRANE, or null for supervisor and foremen
    """

    collection_name = "staff"
    natural_key = ("employeeNo",)
