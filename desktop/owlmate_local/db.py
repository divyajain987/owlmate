"""SQLite storage: practice rounds and the answers given in them."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

# Each entry moves the database up one version (PRAGMA user_version). Only ever append.
MIGRATIONS = [
    """
    CREATE TABLE rounds (
        id              INTEGER PRIMARY KEY,
        chapter_key     TEXT NOT NULL,
        kind            TEXT NOT NULL CHECK (kind IN ('chapter', 'retry_wrong')),
        parent_round_id INTEGER REFERENCES rounds(id),
        question_ids    TEXT NOT NULL,          -- JSON list, in the order shown
        started_at      TEXT NOT NULL,
        finished_at     TEXT
    );
    CREATE INDEX rounds_chapter ON rounds(chapter_key, started_at);

    CREATE TABLE answers (
        round_id    INTEGER NOT NULL REFERENCES rounds(id),
        question_id TEXT NOT NULL,
        chosen      TEXT NOT NULL,
        is_correct  INTEGER NOT NULL CHECK (is_correct IN (0, 1)),
        answered_at TEXT NOT NULL,
        PRIMARY KEY (round_id, question_id)
    );
    CREATE INDEX answers_question ON answers(question_id, answered_at);
    """,
    # v2: students, sign-in sessions, and an owner for each round.
    # Rounds played before v2 have no student; the first student to register takes them over.
    """
    CREATE TABLE students (
        id            INTEGER PRIMARY KEY,
        first_name    TEXT NOT NULL,
        last_name     TEXT NOT NULL,
        school        TEXT NOT NULL,
        board         TEXT NOT NULL,
        grade         INTEGER NOT NULL CHECK (grade BETWEEN 1 AND 12),
        section       TEXT,
        date_of_birth TEXT,
        parent_email  TEXT,
        pin_hash      TEXT NOT NULL,
        created_at    TEXT NOT NULL
    );

    CREATE TABLE sessions (
        token_hash  TEXT PRIMARY KEY,
        student_id  INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        created_at  TEXT NOT NULL
    );

    ALTER TABLE rounds ADD COLUMN student_id INTEGER REFERENCES students(id);
    CREATE INDEX rounds_student ON rounds(student_id, chapter_key);
    """,
    # v3: students log in with email + password, and the email is confirmed by an emailed code.
    # (Needs SQLite 3.35+ for DROP COLUMN.) A student made under v2 has a PIN but no email, so they
    # can never log in: their account is removed and any rounds they played go back to "no owner",
    # which the first student to confirm an email takes over. The app backs up the database first.
    """
    DELETE FROM sessions;
    UPDATE rounds SET student_id = NULL WHERE student_id IS NOT NULL;
    DELETE FROM students;

    ALTER TABLE students ADD COLUMN email TEXT;              -- lower case; the login name
    ALTER TABLE students ADD COLUMN email_verified_at TEXT;  -- NULL until the code is confirmed
    ALTER TABLE students ADD COLUMN password_hash TEXT;
    ALTER TABLE students DROP COLUMN pin_hash;
    CREATE UNIQUE INDEX students_email ON students(email);

    -- A 6-digit code emailed to the student: purpose 'verify' (confirm the email) or 'reset'
    -- (forgot password). Only a salted hash is stored; a code works once, for 15 minutes,
    -- and dies after 5 wrong guesses.
    CREATE TABLE email_codes (
        id          INTEGER PRIMARY KEY,
        student_id  INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
        purpose     TEXT NOT NULL CHECK (purpose IN ('verify', 'reset')),
        salt        TEXT NOT NULL,
        code_hash   TEXT NOT NULL,
        created_at  TEXT NOT NULL,
        expires_at  TEXT NOT NULL,
        attempts    INTEGER NOT NULL DEFAULT 0,
        used_at     TEXT
    );
    CREATE INDEX email_codes_student ON email_codes(student_id, purpose, created_at);
    """,
]


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def _backup_before_upgrade(conn: sqlite3.Connection, db_path: Path, version: int) -> None:
    """Keep a copy of an existing database before changing its layout."""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = db_path.with_name(f"{db_path.name}.before-v{version + 1}-{stamp}.bak")
    dst = sqlite3.connect(target)
    try:
        conn.backup(dst)
    finally:
        dst.close()
    print(f"Upgrading {db_path.name} from v{version}. A copy is saved as {target.name}")


def migrate(db_path: Path) -> int:
    conn = connect(db_path)
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version > len(MIGRATIONS):
            raise RuntimeError(
                f"{db_path} is from a newer OwlMate (schema v{version}); update the app first"
            )
        if 0 < version < len(MIGRATIONS):
            _backup_before_upgrade(conn, db_path, version)
        for i in range(version, len(MIGRATIONS)):
            with conn:
                conn.executescript(MIGRATIONS[i])
                conn.execute(f"PRAGMA user_version = {i + 1}")
        return len(MIGRATIONS)
    finally:
        conn.close()


@contextmanager
def session(db_path: Path) -> Iterator[sqlite3.Connection]:
    conn = connect(db_path)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def backup(db_path: Path, backup_dir: Path) -> Path:
    """Consistent copy of the database (safe while the app is running)."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = backup_dir / f"owlmate-{stamp}.db"
    n = 1
    while target.exists():
        n += 1
        target = backup_dir / f"owlmate-{stamp}-{n}.db"
    src = connect(db_path)
    dst = sqlite3.connect(target)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    return target
