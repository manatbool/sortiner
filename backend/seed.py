"""Idempotent sample data. All people and data are fictional."""

import argparse
import asyncio
import sys
from datetime import datetime, timezone

from app.config import get_settings
from app.db import close_database, get_database
from app.repositories import Repositories

PLANT = {"plantName": "Sample Plant", "timezone": "America/New_York"}

AREAS = [
    *[(f"L{n}", f"Laser {n}", "LASER") for n in range(1, 9)],
    *[(f"PS{n}", f"Small Press {n}", "PRESS_SMALL") for n in range(1, 5)],
    ("PL1", "Large Press 1", "PRESS_LARGE"),
    *[(f"PK{n}", f"Packing Table {n}", "PACKING_TABLE") for n in range(1, 3)],
]

ROLES = [
    ("SUPERVISOR", "Supervisor", "EMPLOYEE_NO_PIN"),
    ("FOREMAN", "Foreman", "EMPLOYEE_NO_PIN"),
    ("LASER_OPERATOR", "Laser Operator", "EMPLOYEE_NO_PIN"),
    ("PACKER", "Packer", "PIN_ONLY"),
    ("FORKLIFT_OPERATOR", "Forklift Operator", "PIN_ONLY"),
    ("CRANE_OPERATOR", "Crane Operator", "PIN_ONLY"),
]

# employee number -> area codes; anyone not listed has none
AREA_ASSIGNMENTS = {
    "ST-104": ("L1", "L2", "L3"),
    "ST-109": ("L4", "L5", "L6"),
    "ST-115": ("L7", "L8"),
    **{employee_no: ("PK1",) for employee_no in ("ST-201", "ST-208", "ST-214")},
    **{employee_no: ("PK2",) for employee_no in ("ST-219", "ST-223", "ST-230")},
}

STAFF = [
    ("S-001", "Marguerite Ashdown", "SUPERVISOR", None),
    ("F-012", "Tomas Herrera", "FOREMAN", None),
    ("F-018", "Ingrid Vestergaard", "FOREMAN", None),
    ("ST-104", "Nadia Kowalski", "LASER_OPERATOR", "LASER"),
    ("ST-109", "Ramon Delgado", "LASER_OPERATOR", "LASER"),
    ("ST-115", "Hector Valdes", "LASER_OPERATOR", "LASER"),
    ("ST-201", "Elena Morales", "PACKER", "PACKING"),
    ("ST-208", "Samuel Okafor", "PACKER", "PACKING"),
    ("ST-214", "Lucia Benitez", "PACKER", "PACKING"),
    ("ST-219", "David Lindholm", "PACKER", "PACKING"),
    ("ST-223", "Patricia Navarro", "PACKER", "PACKING"),
    ("ST-230", "Omar Farouk", "PACKER", "PACKING"),
    ("ST-305", "Jorge Paredes", "FORKLIFT_OPERATOR", "FORKLIFT"),
    ("ST-312", "Marek Zielinski", "FORKLIFT_OPERATOR", "FORKLIFT"),
    ("ST-402", "Clara Solis", "CRANE_OPERATOR", "CRANE"),
    ("ST-407", "Victor Alarcon", "CRANE_OPERATOR", "CRANE"),
]

SHIFT_TEMPLATES = [
    ("DAY", "07:00", "15:00", False),
    ("AFTERNOON", "15:00", "23:00", False),
    ("NIGHT", "23:00", "07:00", True),
]

WORKDAYS = ("MON", "TUE", "WED", "THU", "FRI")
# (shift name, end weekday) -> hours that differ from the template
SCHEDULE_OVERRIDES = {("NIGHT", "MON"): {"start": "01:00"}}

CALENDAR_EXCEPTIONS = [("2027-01-04", "closed", "Sample holiday")]

# Fictional orders: (orderNo, customer, material, thickness mm, line, priority)
ORDERS = [
    ("SO-1000", "Demo Industries", "Aluminium", 2.0, "LASER", "HIGH"),
    ("SO-1001", "Example Fabrication", "Mild steel", 3.0, "LASER", "NORMAL"),
    ("SO-1002", "Sample Metalworks", "Stainless steel", 1.5, "PRESS", "LOW"),
]
# This one is already cutting: (orderNo, laser code, operator employee number)
CUTTING_ORDER = ("SO-1000", "L1", "ST-104")
# (label, pieces, container, paper, needsCrane)
SKIDS = [
    ("SO-1000-A", 50, "SKID", ["TOP", "BOTTOM"], True),
    ("SO-1000-B", 20, "MEDIUM_BOX", [], False),
]


async def seed_orders(repos: Repositories, area_ids: dict, staff_ids: dict) -> None:
    """Insert only, so re-seeding never resets an order."""
    cutting_no, laser_code, operator = CUTTING_ORDER
    fields = ("orderNo", "customer", "material", "thickness", "line", "priority")
    for row in ORDERS:
        doc = {**dict(zip(fields, row)), "status": "WAITING"}
        if doc["orderNo"] == cutting_no:
            doc.update(
                status="CUTTING",
                packingMode="TABLE",
                laserId=area_ids[laser_code],
                startedBy=staff_ids[operator],
                startedAt=datetime.now(timezone.utc),
            )
        await repos.orders.insert(doc)

    for order in await repos.orders.list_all(orderNo=cutting_no):
        for label, pieces, container, paper, needs_crane in SKIDS:
            await repos.skids.insert(
                {
                    "orderId": order["id"],
                    "label": label,
                    "piecesPerPackage": pieces,
                    "container": container,
                    "paper": paper,
                    "cornerProtectors": True,
                    "stretchFilm": True,
                    "weightClass": "MEDIUM",
                    "handling": "NORMAL",
                    "skeleton": "LIGHT",
                    "needsCrane": needs_crane,
                    "status": "CAPTURED",
                }
            )


async def seed(repos: Repositories) -> None:
    await repos.ensure_indexes()
    # Insert only, so a changed plant timezone survives re-seeding.
    await repos.plant_settings.upsert({}, {}, on_insert=PLANT)

    area_ids = {}
    for code, name, area_type in AREAS:
        area_ids[code] = await repos.areas.upsert(
            {"code": code}, {"name": name, "type": area_type}, {"active": True}
        )

    for code, name, access_type in ROLES:
        await repos.roles.upsert({"code": code}, {"name": name, "accessType": access_type})

    staff_ids = {}
    for employee_no, name, role, group in STAFF:
        assigned = [area_ids[code] for code in AREA_ASSIGNMENTS.get(employee_no, ())]
        staff_ids[employee_no] = await repos.staff.upsert(
            {"employeeNo": employee_no},
            {"name": name, "role": role, "group": group, "areaIds": assigned},
            {"active": True, "pinHash": None, "createdAt": datetime.now(timezone.utc)},
        )

    for name, start, end, crosses in SHIFT_TEMPLATES:
        hours = {"start": start, "end": end}
        shift_id = await repos.shift_templates.upsert(
            {"name": name}, {**hours, "crossesMidnight": crosses}
        )
        for weekday in WORKDAYS:
            await repos.weekly_schedule.upsert(
                {"shiftId": shift_id, "endWeekday": weekday},
                {**hours, **SCHEDULE_OVERRIDES.get((name, weekday), {})},
            )

    for date, mode, note in CALENDAR_EXCEPTIONS:
        await repos.calendar_exceptions.upsert({"date": date}, {"mode": mode, "note": note})

    await seed_orders(repos, area_ids, staff_ids)


async def run() -> None:
    repos = Repositories.from_db(get_database())
    try:
        await seed(repos)
        for name in ("areas", "roles", "staff", "shift_templates", "weekly_schedule", "calendar_exceptions", "orders", "skids"):
            print(f"{name}: {await getattr(repos, name).count()}")
    finally:
        close_database()


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed Sortiner sample data.")
    parser.add_argument("--force", action="store_true", help="allow running in production")
    args = parser.parse_args()
    if get_settings().is_production and not args.force:
        print("Refusing to seed: APP_ENV=production. Pass --force to override.")
        return 1
    try:
        asyncio.run(run())
    except Exception as exc:
        print(f"Seed failed: {type(exc).__name__}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
