"""PIN sign-in, lockout and session tokens. PINs, hashes and tokens are never logged."""

import asyncio
import re
import secrets
import time
import uuid
from datetime import datetime, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError

from app.config import Settings
from app.repositories import Repositories

PIN_PATTERN = r"^[0-9]{4,6}$"
EMPLOYEE_NO_PIN = "EMPLOYEE_NO_PIN"
PIN_ONLY = "PIN_ONLY"
MIN_SECRET_LENGTH = 32
ALGORITHM = "HS256"
SAVE_RETRIES = 20

clock = time.time
_hasher = PasswordHasher()
# Verified when there is nobody to check, so unknown users cost the same work.
_DUMMY_HASH = _hasher.hash(secrets.token_hex(16))
_TEMPORARY_SECRET = secrets.token_urlsafe(48)
_pin_lock = asyncio.Lock()


class InvalidCredentials(Exception):
    pass


class NotAuthenticated(Exception):
    pass


class UnknownStaff(Exception):
    pass


class DuplicatePin(Exception):
    pass


def signing_secret(settings: Settings) -> str:
    if len(settings.jwt_secret) >= MIN_SECRET_LENGTH:
        return settings.jwt_secret
    if settings.is_development:
        return _TEMPORARY_SECRET
    raise RuntimeError(f"JWT_SECRET must be at least {MIN_SECRET_LENGTH} characters")


def _verify(pin_hash: str, pin: str) -> bool:
    try:
        return _hasher.verify(pin_hash, pin)
    except (Argon2Error, InvalidHashError):
        return False


async def _matching(candidates: list[dict], pin: str) -> list[dict]:
    if not candidates:
        await asyncio.to_thread(_verify, _DUMMY_HASH, pin)
    return [c for c in candidates if await asyncio.to_thread(_verify, c["pinHash"], pin)]


async def _access_types(repos: Repositories) -> dict[str, str]:
    return {role["code"]: role["accessType"] for role in await repos.roles.list_all()}


async def _claim_attempt(repos: Repositories, settings: Settings, key: str, now: float) -> str:
    """Counts the attempt before the PIN is checked, so parallel guesses cannot pass the limit."""
    lockout = settings.login_lockout_minutes * 60
    attempt_id = uuid.uuid4().hex
    for _ in range(SAVE_RETRIES):
        record = await repos.login_attempts.get(key) or {}
        if record.get("lockedUntil", 0) > now:
            break
        recent = [a for a in record.get("attempts", []) if a["at"] > now - lockout]
        recent.append({"id": attempt_id, "at": now})
        locks = len(recent) >= settings.login_max_failures
        state = {
            "attempts": recent,
            "lockedUntil": now + lockout if locks else 0,
            "lockedBy": attempt_id if locks else None,
        }
        if await repos.login_attempts.save(key, state, record.get("version", 0)):
            return attempt_id
    raise InvalidCredentials


async def _release_attempt(repos: Repositories, key: str, attempt_id: str) -> None:
    """Removes a successful attempt, leaving earlier failures counted."""
    for _ in range(SAVE_RETRIES):
        record = await repos.login_attempts.get(key)
        if record is None:
            return
        state = {"attempts": [a for a in record["attempts"] if a["id"] != attempt_id]}
        if record.get("lockedBy") == attempt_id:
            state.update(lockedUntil=0, lockedBy=None)
        if await repos.login_attempts.save(key, state, record["version"]):
            return


def public_staff(member: dict) -> dict:
    return {"id": member["id"], "displayName": member["name"], "role": member["role"]}


def _issue_token(settings: Settings, staff_id: str, issued_at: float) -> tuple[str, str]:
    expires = int(issued_at) + settings.session_ttl_minutes * 60
    claims = {"sub": staff_id, "iat": issued_at, "exp": expires}
    token = jwt.encode(claims, signing_secret(settings), algorithm=ALGORITHM)
    return token, datetime.fromtimestamp(expires, timezone.utc).isoformat()


async def login(
    repos: Repositories,
    settings: Settings,
    pin: str,
    address: str,
    employee_no: str | None = None,
    terminal_group: str | None = None,
) -> dict:
    # Taken before the hash is read, so a PIN reset during sign-in also ends this session.
    started = clock()
    by_group = terminal_group is not None
    key = f"{'group' if by_group else 'employee'}|{terminal_group or employee_no}|{address}"
    attempt_id = await _claim_attempt(repos, settings, key, started)

    if by_group:
        found = await repos.staff.credentials_by_group(terminal_group)
    else:
        member = await repos.staff.credentials_by_employee_no(employee_no)
        found = [member] if member else []
    access, wanted = await _access_types(repos), PIN_ONLY if by_group else EMPLOYEE_NO_PIN
    candidates = [
        m for m in found if m["active"] and m.get("pinHash") and access.get(m["role"]) == wanted
    ]
    matches = await _matching(candidates, pin)
    if len(matches) != 1:
        raise InvalidCredentials

    # A shared terminal keeps its failures, so one person cannot reset them between guesses.
    if by_group:
        await _release_attempt(repos, key, attempt_id)
    else:
        await repos.login_attempts.reset(key)
    token, expires_at = _issue_token(settings, matches[0]["id"], started)
    return {"token": token, "expiresAt": expires_at, "staff": public_staff(matches[0])}


async def authenticate(repos: Repositories, settings: Settings, token: str) -> dict:
    try:
        claims = jwt.decode(
            token,
            signing_secret(settings),
            algorithms=[ALGORITHM],
            options={"require": ["sub", "iat", "exp"]},
        )
    except jwt.InvalidTokenError:
        raise NotAuthenticated
    member = await repos.staff.get_by_id(claims["sub"])
    if not member or not member["active"] or claims["iat"] <= member.get("pinUpdatedAt", 0):
        raise NotAuthenticated
    return member


async def set_pin(repos: Repositories, staff_id: str, pin: str) -> None:
    if not re.fullmatch(PIN_PATTERN, pin):
        raise ValueError("Invalid PIN format")
    async with _pin_lock:
        member = await repos.staff.get_by_id(staff_id)
        if member is None:
            raise UnknownStaff
        access = await _access_types(repos)
        if access.get(member["role"]) == PIN_ONLY:
            others = [
                m
                for m in await repos.staff.credentials_by_group(member["group"])
                if m["id"] != staff_id and m.get("pinHash") and access.get(m["role"]) == PIN_ONLY
            ]
            if others and await _matching(others, pin):
                raise DuplicatePin
        pin_hash = await asyncio.to_thread(_hasher.hash, pin)
        await repos.staff.set_pin_hash(staff_id, pin_hash, clock())
