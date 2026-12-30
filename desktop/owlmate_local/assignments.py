"""Practice tests a parent assigns to children, with the date and time to finish by, and the alerts that go with them.

An assignment is one test for one child. The child is told when it is assigned (a message in their bell that stays until
they dismiss it, and the test stays on their list until they mark it done), again when less than a day is left, and
again when it is overdue (the parent is told then too). The parent is told when the child marks it done.
Times are the local time of this computer, written as 2026-12-30T18:00.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from typing import Any, Callable

DUE_SOON = timedelta(hours=24)
FORMAT = "%Y-%m-%dT%H:%M"


def parse_due(text: str) -> datetime | None:
    try:
        return datetime.strptime(text.strip()[:16], FORMAT)
    except ValueError:
        return None


def pretty(due: datetime) -> str:
    return due.strftime("%a %d %b, %I:%M %p").replace(" 0", " ", 1).replace(", 0", ", ", 1)


def child_notice(conn: sqlite3.Connection, student_id: int, assignment_id: int, kind: str, title: str, body: str, when: str) -> None:
    conn.execute(
        "INSERT INTO notices (recipient, student_id, kind, assignment_id, title, body, created_at) VALUES ('child', ?, ?, ?, ?, ?, ?)",
        (student_id, kind, assignment_id, title, body, when))


def clear_notices(conn: sqlite3.Connection, assignment_id: int, stamp: str, recipient: str | None = None) -> None:
    sql = "UPDATE notices SET read_at = COALESCE(read_at, ?) WHERE assignment_id = ?"
    args: list[Any] = [stamp, assignment_id]
    if recipient:
        sql += " AND recipient = ?"
        args.append(recipient)
    conn.execute(sql, args)


def sweep(conn: sqlite3.Connection, now: datetime, stamp: str, notify_parent: Callable[..., None]) -> int:
    """Raise the "due soon" and "overdue" alerts that are now due, once each. Returns how many were raised."""
    raised = 0
    rows = conn.execute(
        "SELECT a.*, p.title, s.first_name FROM paper_assignments a JOIN papers p ON p.id = a.paper_id"
        " JOIN students s ON s.id = a.student_id WHERE a.status = 'assigned'").fetchall()
    for a in rows:
        due = parse_due(a["due_at"])
        if due is None:
            continue
        have = {r["kind"] for r in conn.execute("SELECT kind FROM notices WHERE assignment_id = ?", (a["id"],))}
        if due < now and "test_overdue" not in have:
            child_notice(conn, a["student_id"], a["id"], "test_overdue", f"Overdue: {a['title']}",
                         f"This practice test was due {pretty(due)}. Please finish it and mark it done.", stamp)
            notify_parent(conn, a["parent_id"], "test_overdue", f"{a['first_name']}'s practice test is overdue",
                          f"“{a['title']}” was due {pretty(due)} and {a['first_name']} hasn't marked it done yet.",
                          assignment_id=a["id"], link="/parent/study-plans/#tests", link_label="See the practice tests")
            raised += 1
        elif now <= due <= now + DUE_SOON and "test_due_soon" not in have and "test_overdue" not in have:
            child_notice(conn, a["student_id"], a["id"], "test_due_soon", f"Due soon: {a['title']}",
                         f"This practice test is due {pretty(due)}.", stamp)
            raised += 1
    return raised
