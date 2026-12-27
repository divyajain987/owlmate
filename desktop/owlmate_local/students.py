"""Accounts on this Mac: parents and their children.

* A **parent** logs in with email + password. The email is confirmed with a 6-digit code sent
  through the SMTP mailbox in desktop/config.env. Parents add children, see their progress and
  keep backups.
* A **child** is a profile under a parent, with a username + password the parent creates. A child
  needs no email, so a child and parent can share an address (or the child can have none).

Parents and children get different kinds of session, and child sessions are refused by every
parent page. This separates people on a shared family Mac; it isn't a defence against someone
with full access to the computer, who can read the database file.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any

BOARDS = {"CBSE": "CBSE", "ICSE": "ICSE", "STATE": "State board", "OTHER": "Other"}
PASSWORD_ITERATIONS = 200_000
SESSION_COOKIE = "owlmate_session"
SESSION_HOURS = 12
PARENT_IDLE_MINUTES = 20  # a parent or the owner left logged in on a shared Mac locks itself

CODE_MINUTES = 15
CODE_MAX_GUESSES = 5
RESEND_SECONDS = 60
MAX_LOGIN_TRIES = 5
LOCKOUT_SECONDS = 60

MIN_PASSWORD = 8        # parents
MIN_CHILD_PASSWORD = 6  # children (set by the parent)
MIN_ADMIN_PASSWORD = 10  # the app owner
MAX_PASSWORD = 128

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SECTION = re.compile(r"^[A-Za-z0-9\- ]{1,10}$")
_USERNAME = re.compile(r"^[a-z0-9][a-z0-9._-]{2,19}$")

NAME_FIELDS = {"first_name": 50, "last_name": 50}
CHILD_TEXT_FIELDS = {**NAME_FIELDS, "school": 120}


def clean(value: Any) -> str:
    return " ".join(str(value or "").split())


def normalise_email(value: Any) -> str:
    return clean(value).lower()


def normalise_username(value: Any) -> str:
    return clean(value).lower()


def email_error(email: str, label: str = "Email") -> str | None:
    if not email:
        return f"{label} is needed."
    if len(email) > 254 or not _EMAIL.match(email):
        return f"That {label.lower()} doesn't look right."
    return None


def username_error(username: str) -> str | None:
    if not username:
        return "A username is needed."
    if not _USERNAME.match(username):
        return "Use 3 to 20 letters or numbers (you can also use . _ -), starting with a letter or number."
    return None


def password_error(
    password: str, confirm: str | None, login_name: str = "", min_length: int = MIN_PASSWORD
) -> tuple[str, str] | None:
    """(field, message) for the first problem, or None."""
    if len(password) < min_length:
        return "password", f"The password needs at least {min_length} characters."
    if len(password) > MAX_PASSWORD:
        return "password", f"The password is too long (at most {MAX_PASSWORD} characters)."
    if login_name and password.lower() == login_name:
        return "password", "The password can't be the same as the login name."
    if confirm is not None and password != confirm:
        return "password_confirm", "The two passwords don't match."
    return None


def _names(body: dict[str, Any], fields: dict[str, int], out: dict[str, Any], errors: dict[str, str]) -> None:
    for name, limit in fields.items():
        v = clean(body.get(name))
        label = name.replace("_", " ").capitalize()
        if not v:
            errors[name] = f"{label} is needed."
        elif len(v) > limit:
            errors[name] = f"{label} is too long (at most {limit} characters)."
        out[name] = v


def validate_parent(body: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    """Parent registration. Returns (clean values, errors by field)."""
    out: dict[str, Any] = {}
    errors: dict[str, str] = {}
    _names(body, NAME_FIELDS, out, errors)
    out["email"] = normalise_email(body.get("email"))
    if msg := email_error(out["email"]):
        errors["email"] = msg
    password = str(body.get("password") or "")
    if problem := password_error(password, str(body.get("password_confirm") or ""), out["email"]):
        errors[problem[0]] = problem[1]
    out["password"] = password
    return out, errors


def validate_child(body: dict[str, Any], *, creating: bool) -> tuple[dict[str, Any], dict[str, str]]:
    """A child's details. When `creating`, also the username and password."""
    out: dict[str, Any] = {}
    errors: dict[str, str] = {}
    _names(body, CHILD_TEXT_FIELDS, out, errors)

    try:
        grade = int(body.get("grade"))
        if not 1 <= grade <= 12:
            raise ValueError
        out["grade"] = grade
    except (TypeError, ValueError):
        errors["grade"] = "Choose a grade from 1 to 12."

    board = clean(body.get("board")).upper()
    if board not in BOARDS:
        errors["board"] = "Choose a board."
    out["board"] = board

    section = clean(body.get("section"))
    if section and not _SECTION.match(section):
        errors["section"] = "Use letters or numbers, like B or 6-B."
    out["section"] = section or None

    dob = clean(body.get("date_of_birth"))
    out["date_of_birth"] = None
    if dob:
        try:
            d = date.fromisoformat(dob)
            if not date(1990, 1, 1) <= d < date.today():
                raise ValueError
            out["date_of_birth"] = d.isoformat()
        except ValueError:
            errors["date_of_birth"] = "Enter a real date of birth."

    if creating:
        out["username"] = normalise_username(body.get("username"))
        if msg := username_error(out["username"]):
            errors["username"] = msg
        password = str(body.get("password") or "")
        problem = password_error(
            password, str(body.get("password_confirm") or ""), out["username"], MIN_CHILD_PASSWORD
        )
        if problem:
            errors[problem[0]] = problem[1]
        out["password"] = password
    return out, errors


# ---- passwords ----------------------------------------------------------------------------------

def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PASSWORD_ITERATIONS)
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${salt.hex()}${digest.hex()}"


def check_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        _, iterations, salt, digest = stored.split("$")
        got = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
    except ValueError:
        return False
    return hmac.compare_digest(got.hex(), digest)


# A real hash to check against when the account is unknown, so a missing account takes as long as a
# wrong password and the login screen doesn't reveal which logins exist.
DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


# ---- emailed codes ------------------------------------------------------------------------------

def new_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_code(code: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{code}".encode()).hexdigest()


def check_code(code: str, salt: str, stored: str) -> bool:
    return hmac.compare_digest(hash_code(clean(code), salt), stored)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def code_expiry() -> str:
    return iso(datetime.now(timezone.utc) + timedelta(minutes=CODE_MINUTES))


def seconds_since(stamp: str) -> float:
    return (datetime.now(timezone.utc) - datetime.fromisoformat(stamp)).total_seconds()


def is_expired(stamp: str) -> bool:
    return datetime.fromisoformat(stamp) <= datetime.now(timezone.utc)


def email_text(purpose: str, first_name: str, code: str) -> tuple[str, str]:
    if purpose == "verify":
        subject = "Your OwlMate verification code"
        what = "confirm your email address"
    elif purpose == "change_email":
        subject = "Your OwlMate code to change your email"
        what = "confirm this as your new OwlMate login email"
    else:
        subject = "Your OwlMate password reset code"
        what = "choose a new password"
    body = (
        f"Hi {first_name},\n\n"
        f"Your OwlMate code to {what} is:\n\n    {code}\n\n"
        f"It works for {CODE_MINUTES} minutes. If you didn't ask for this, you can ignore this email.\n"
    )
    return subject, body


def email_changed_notice(first_name: str, new_email: str) -> tuple[str, str]:
    """Sent to the OLD address after a change, in case the owner didn't do it themselves."""
    return (
        "Your OwlMate login email was changed",
        f"Hi {first_name},\n\nYour OwlMate login email was just changed to {new_email}.\n\n"
        "If this was you, there's nothing to do. If it wasn't, someone with your password did it: "
        "ask whoever runs OwlMate on your Mac to set a new password with "
        "`python -m owlmate_local reset-password`.\n",
    )


# ---- sessions and limits ------------------------------------------------------------------------

def new_session_token() -> tuple[str, str]:
    """(token for the cookie, hash to store). Only the hash is kept in the database."""
    token = secrets.token_urlsafe(32)
    return token, token_hash(token)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class AttemptLimiter:
    """After MAX_LOGIN_TRIES wrong attempts for a key, wait LOCKOUT_SECONDS."""

    def __init__(self) -> None:
        self._fails: dict[str, list[float]] = {}

    def wait_seconds(self, key: str) -> int:
        fails = self._fails.get(key, [])
        if len(fails) < MAX_LOGIN_TRIES:
            return 0
        left = LOCKOUT_SECONDS - (time.monotonic() - fails[-1])
        if left <= 0:
            self._fails.pop(key, None)
            return 0
        return int(left) + 1

    def failed(self, key: str) -> None:
        self._fails.setdefault(key, []).append(time.monotonic())

    def succeeded(self, key: str) -> None:
        self._fails.pop(key, None)


# ---- what the pages are shown -------------------------------------------------------------------

def public_parent(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "email": row["email"],
        "first_name": row["first_name"],
        "last_name": row["last_name"],
        "pending_email": row["pending_email"],  # an email change waiting for its code, or None
    }


def public_admin(row: Any) -> dict[str, Any]:
    return {"id": row["id"], "email": row["email"], "name": row["name"]}


def public_child(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "first_name": row["first_name"],
        "last_name": row["last_name"],
        "username": row["username"],
        "has_password": bool(row["password_hash"]),
        "school": row["school"],
        "board": row["board"],
        "board_name": BOARDS.get(row["board"], row["board"]),
        "grade": row["grade"],
        "section": row["section"],
        "date_of_birth": row["date_of_birth"],
    }
