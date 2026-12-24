"""Students on this Mac: registration checks, PINs and sign-in sessions.

A 4-digit PIN keeps siblings out of each other's progress on a shared family Mac.
It is not real security (anyone with the Mac can read the database); real sign-in
comes with the cloud version.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from datetime import date
from typing import Any

BOARDS = {"CBSE": "CBSE", "ICSE": "ICSE", "STATE": "State board", "OTHER": "Other"}
PIN_ITERATIONS = 200_000
SESSION_COOKIE = "owlmate_session"
SESSION_HOURS = 12
MAX_PIN_TRIES = 5
LOCKOUT_SECONDS = 60

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PIN = re.compile(r"^\d{4}$")
_SECTION = re.compile(r"^[A-Za-z0-9\- ]{1,10}$")

TEXT_FIELDS = {"first_name": 50, "last_name": 50, "school": 120}


def _clean(value: Any) -> str:
    return " ".join(str(value or "").split())


def validate_registration(body: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    """Return (clean values, errors by field). Errors are short, child-friendly sentences."""
    out: dict[str, Any] = {}
    errors: dict[str, str] = {}

    for name, limit in TEXT_FIELDS.items():
        v = _clean(body.get(name))
        label = name.replace("_", " ").capitalize()
        if not v:
            errors[name] = f"{label} is needed."
        elif len(v) > limit:
            errors[name] = f"{label} is too long (at most {limit} characters)."
        out[name] = v

    try:
        grade = int(body.get("grade"))
        if not 1 <= grade <= 12:
            raise ValueError
        out["grade"] = grade
    except (TypeError, ValueError):
        errors["grade"] = "Choose a grade from 1 to 12."

    board = _clean(body.get("board")).upper()
    if board not in BOARDS:
        errors["board"] = "Choose a board."
    out["board"] = board

    section = _clean(body.get("section"))
    if section and not _SECTION.match(section):
        errors["section"] = "Use letters or numbers, like B or 6-B."
    out["section"] = section or None

    dob = _clean(body.get("date_of_birth"))
    out["date_of_birth"] = None
    if dob:
        try:
            d = date.fromisoformat(dob)
            if not date(1990, 1, 1) <= d < date.today():
                raise ValueError
            out["date_of_birth"] = d.isoformat()
        except ValueError:
            errors["date_of_birth"] = "Enter a real date of birth."

    email = _clean(body.get("parent_email")).lower()
    if email and (len(email) > 254 or not _EMAIL.match(email)):
        errors["parent_email"] = "That email doesn't look right."
    out["parent_email"] = email or None

    pin = str(body.get("pin") or "")
    if not _PIN.match(pin):
        errors["pin"] = "The PIN must be exactly 4 digits."
    elif pin != str(body.get("pin_confirm") or ""):
        errors["pin_confirm"] = "The two PINs don't match."
    out["pin"] = pin
    return out, errors


def hash_pin(pin: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, PIN_ITERATIONS)
    return f"pbkdf2_sha256${PIN_ITERATIONS}${salt.hex()}${digest.hex()}"


def check_pin(pin: str, stored: str) -> bool:
    try:
        _, iterations, salt, digest = stored.split("$")
        got = hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt), int(iterations))
    except ValueError:
        return False
    return hmac.compare_digest(got.hex(), digest)


def new_session_token() -> tuple[str, str]:
    """(token for the cookie, hash to store). Only the hash is kept in the database."""
    token = secrets.token_urlsafe(32)
    return token, token_hash(token)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class PinLimiter:
    """After MAX_PIN_TRIES wrong PINs for a student, wait LOCKOUT_SECONDS before trying again."""

    def __init__(self) -> None:
        self._fails: dict[int, list[float]] = {}

    def wait_seconds(self, student_id: int) -> int:
        fails = self._fails.get(student_id, [])
        if len(fails) < MAX_PIN_TRIES:
            return 0
        left = LOCKOUT_SECONDS - (time.monotonic() - fails[-1])
        if left <= 0:
            self._fails.pop(student_id, None)
            return 0
        return int(left) + 1

    def failed(self, student_id: int) -> None:
        self._fails.setdefault(student_id, []).append(time.monotonic())

    def succeeded(self, student_id: int) -> None:
        self._fails.pop(student_id, None)


def public_profile(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "first_name": row["first_name"],
        "last_name": row["last_name"],
        "school": row["school"],
        "board": row["board"],
        "board_name": BOARDS.get(row["board"], row["board"]),
        "grade": row["grade"],
        "section": row["section"],
        "date_of_birth": row["date_of_birth"],
        "parent_email": row["parent_email"],
    }
