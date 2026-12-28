from dataclasses import dataclass, fields

from app.repositories.areas import AreasRepository
from app.repositories.attendance import AttendanceRepository
from app.repositories.calendar_exceptions import CalendarExceptionsRepository
from app.repositories.events import EventsRepository
from app.repositories.login_attempts import LoginAttemptsRepository
from app.repositories.orders import OrdersRepository
from app.repositories.plant_settings import PlantSettingsRepository
from app.repositories.roles import RolesRepository
from app.repositories.shift_templates import ShiftTemplatesRepository
from app.repositories.skids import SkidsRepository
from app.repositories.staff import StaffRepository
from app.repositories.weekly_schedule import WeeklyScheduleRepository


@dataclass
class Repositories:
    plant_settings: PlantSettingsRepository
    areas: AreasRepository
    roles: RolesRepository
    staff: StaffRepository
    shift_templates: ShiftTemplatesRepository
    weekly_schedule: WeeklyScheduleRepository
    calendar_exceptions: CalendarExceptionsRepository
    attendance: AttendanceRepository
    login_attempts: LoginAttemptsRepository
    events: EventsRepository
    orders: OrdersRepository
    skids: SkidsRepository

    @classmethod
    def from_db(cls, db) -> "Repositories":
        return cls(**{f.name: f.type(db) for f in fields(cls)})

    async def ensure_indexes(self) -> None:
        for f in fields(self):
            await getattr(self, f.name).ensure_indexes()
