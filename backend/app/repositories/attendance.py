from app.repositories.base import Repository


class AttendanceRepository(Repository):
    """Schema only; no routes yet.

    Unique key: shiftDate ("YYYY-MM-DD") + shiftId + staffId
    Fields: id, shiftDate, shiftId, staffId,
            status ("present" | "pending" | "absent"),
            updatedAt (timezone-aware UTC datetime), updatedBy (staff id)
    """

    collection_name = "attendance"
    natural_key = ("shiftDate", "shiftId", "staffId")
