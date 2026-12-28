"""Set a staff PIN directly. For development; production needs --force and a confirmation."""

import argparse
import asyncio
import sys
from getpass import getpass

from app.config import get_settings
from app.db import close_database, get_database
from app.repositories import Repositories
from app.services import auth


def open_repositories() -> Repositories:
    return Repositories.from_db(get_database())


async def apply_pin(employee_no: str, pin: str) -> None:
    try:
        repos = open_repositories()
        member = await repos.staff.credentials_by_employee_no(employee_no)
        if member is None:
            raise auth.UnknownStaff
        await auth.set_pin(repos, member["id"], pin)
    finally:
        close_database()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Set a Sortiner staff PIN.")
    parser.add_argument("--force", action="store_true", help="allow running outside development")
    args = parser.parse_args(argv)
    if not get_settings().is_development:
        if not args.force:
            print("Refusing to set a PIN outside development. Pass --force to override.")
            return 1
        if input("This changes a PIN on a live database. Type YES to continue: ") != "YES":
            print("Cancelled.")
            return 1
    try:
        asyncio.run(apply_pin(getpass("Employee number: ").strip(), getpass("New PIN: ")))
    except ValueError:
        print("The PIN must be 4 to 6 digits.")
        return 1
    except auth.UnknownStaff:
        print("Staff member not found.")
        return 1
    except auth.DuplicatePin:
        print("PIN not available. Choose another one.")
        return 1
    except Exception as exc:
        print(f"Could not set the PIN: {type(exc).__name__}")
        return 1
    print("PIN set.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
