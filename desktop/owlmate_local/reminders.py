"""Exam reminders: who gets told what, and when.

Rules are plain arithmetic, no AI, so a parent can see why a message came:

* **Exam soon:** for an exam in the calendar, a reminder 7 days, 3 days, 1 day and on the day before it.
* **Preparation:** within 14 days of an exam, on the topics it covers (or the whole subject if none were
  chosen), compare how much of the question bank the student has tried and how much of that was right
  with what is wanted by now. Behind: "low preparation". No practice at all on those topics for 3 days
  and not yet well prepared: "no practice". Each is repeated at most every 2 days.
* **Quiet:** a parent can snooze or turn off one exam's reminders until the exam is over.

An alert shows inside the app for the parent and for the child. The parent also gets it by email and
WhatsApp if those are set up (a child has no email or phone of their own).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from .academic import KIND_NAMES
from .qbank import SUBJECT_NAMES, QuestionBank

MILESTONES = (0, 1, 3, 7)  # days before an exam that a reminder is due
WINDOW_DAYS = 14  # preparation is checked from this many days before an exam
READY_COVERAGE = 0.8  # tried this much of the questions...
READY_ACCURACY = 0.7  # ...and got this much of them right: well prepared, no nagging
MIN_ACCURACY = 0.6
QUIET_DAYS = 3  # no practice on the exam's topics for this long counts as "not practising"
NAG_GAP_DAYS = 2  # preparation alerts are repeated at most this often
SNOOZE_DAYS = {"snooze_1": 1, "snooze_3": 3, "snooze_7": 7}
MUTE_ACTIONS = (*SNOOZE_DAYS, "disable", "enable")


def required_coverage(days_left: int) -> float:
    """How much of the exam's questions should have been tried by now: 30% at 14 days, 80% on the day."""
    return 0.8 - 0.5 * min(max(days_left, 0), WINDOW_DAYS) / WINDOW_DAYS


WEAK_BELOW = 0.6  # a chapter is "weak" when under this share of what was tried is right...
WEAK_MIN_SEEN = 3  # ...once at least this many of its questions have been tried


@dataclass
class ChapterPrep:
    key: str
    chapter_no: int
    title: str
    subject_name: str
    total: int
    seen: int
    right: int

    @property
    def status(self) -> str:
        if self.seen == 0:
            return "not_started"
        if self.seen >= WEAK_MIN_SEEN and self.right / self.seen < WEAK_BELOW:
            return "weak"
        return "covered" if self.seen >= self.total else "in_progress"


@dataclass
class Prep:
    total: int
    seen: int
    right: int
    recent: int  # answers on these topics in the last QUIET_DAYS
    topics: list[str]
    subject_name: str | None
    chapters: list[ChapterPrep]

    @property
    def coverage(self) -> float:
        return self.seen / self.total if self.total else 0.0

    @property
    def accuracy(self) -> float:
        return self.right / self.seen if self.seen else 0.0

    @property
    def ready(self) -> bool:
        return (
            self.coverage >= READY_COVERAGE and self.accuracy >= READY_ACCURACY
            and not self.with_status("weak") and not self.with_status("not_started")
        )

    def with_status(self, status: str) -> list[ChapterPrep]:
        return [c for c in self.chapters if c.status == status]


# ---- who an event is for, and whether it is quiet -------------------------------------------------

def events_for_student(conn: sqlite3.Connection, student: sqlite3.Row) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM calendar_events WHERE student_id = ? OR (student_id IS NULL AND parent_id = ?)"
        " ORDER BY start_date, id",
        (student["id"], student["parent_id"]),
    ).fetchall()


def mute_state(conn: sqlite3.Connection, event_id: int, today: date) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM event_mutes WHERE event_id = ?", (event_id,)).fetchone()
    if row is None:
        return {"state": "on", "snoozed_until": None}
    if row["disabled"]:
        return {"state": "off", "snoozed_until": None}
    if row["snoozed_until"] and date.fromisoformat(row["snoozed_until"]) >= today:
        return {"state": "snoozed", "snoozed_until": row["snoozed_until"]}
    return {"state": "on", "snoozed_until": None}


def is_quiet(conn: sqlite3.Connection, event_id: int, today: date) -> bool:
    return mute_state(conn, event_id, today)["state"] != "on"


def set_mute(conn: sqlite3.Connection, event_id: int, action: str, today: date) -> dict[str, Any]:
    if action not in MUTE_ACTIONS:
        raise ValueError("Unknown action")
    if action == "enable":
        conn.execute("DELETE FROM event_mutes WHERE event_id = ?", (event_id,))
    else:
        until = (today + timedelta(days=SNOOZE_DAYS[action])).isoformat() if action in SNOOZE_DAYS else None
        conn.execute(
            "INSERT INTO event_mutes (event_id, snoozed_until, disabled, updated_at) VALUES (?, ?, ?, ?)"
            " ON CONFLICT(event_id) DO UPDATE SET snoozed_until = excluded.snoozed_until,"
            " disabled = excluded.disabled, updated_at = excluded.updated_at",
            (event_id, until, 1 if action == "disable" else 0, datetime.now().isoformat(timespec="seconds")),
        )
    return mute_state(conn, event_id, today)


# ---- how prepared is the student -------------------------------------------------------------------

def prepare(
    conn: sqlite3.Connection, bank: QuestionBank, approved: set[str], student: sqlite3.Row,
    event: sqlite3.Row, today: date,
) -> Prep | None:
    """None when the exam names no topics and no subject, so there is nothing to measure."""
    keys = json.loads(event["chapter_keys"]) if event["chapter_keys"] else []
    chapters = [
        c for c in bank.chapters.values()
        if c.grade == student["grade"] and (c.key in keys if keys else c.subject == event["subject"])
    ]
    if not chapters:
        return None
    live = {c.key: [q["id"] for q in c.live_questions(approved)] for c in chapters}
    ids = {qid for qids in live.values() for qid in qids}
    if not ids:
        return None
    latest: dict[str, bool] = {}
    recent = 0
    since = (today - timedelta(days=QUIET_DAYS)).isoformat()
    for a in conn.execute(
        "SELECT a.question_id, a.is_correct, a.answered_at FROM answers a JOIN rounds r ON r.id = a.round_id"
        " WHERE r.student_id = ? ORDER BY a.answered_at, a.rowid",
        (student["id"],),
    ):
        if a["question_id"] in ids:
            latest[a["question_id"]] = bool(a["is_correct"])
            if a["answered_at"][:10] >= since:
                recent += 1
    subject = chapters[0].subject
    detail = [
        ChapterPrep(
            key=c.key, chapter_no=c.chapter_no, title=c.title, subject_name=SUBJECT_NAMES.get(c.subject, c.subject),
            total=len(live[c.key]), seen=sum(1 for q in live[c.key] if q in latest),
            right=sum(1 for q in live[c.key] if latest.get(q)),
        )
        for c in sorted(chapters, key=lambda c: (c.subject, c.chapter_no)) if live[c.key]
    ]
    return Prep(
        total=len(ids), seen=len(latest), right=sum(latest.values()), recent=recent,
        topics=[c.title for c in sorted(chapters, key=lambda c: c.chapter_no)],
        subject_name=SUBJECT_NAMES.get(subject, subject) if len({c.subject for c in chapters}) == 1 else None,
        chapters=detail,
    )


# ---- the words ---------------------------------------------------------------------------------------

def when(days_left: int) -> str:
    return "today" if days_left <= 0 else "tomorrow" if days_left == 1 else f"in {days_left} days"


def nice_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.strftime('%a')} {d.day} {d.strftime('%b %Y')}"


def prep_line(prep: Prep | None) -> str:
    if prep is None:
        return "No topics were chosen for this exam, so preparation can't be measured."
    line = (f"So far {prep.seen} of {prep.total} practice questions on these topics have been tried "
            f"({round(100 * prep.coverage)}%) and {round(100 * prep.accuracy)}% of those were right.")
    detail = breakdown(prep)
    return f"{line} {detail}" if detail else line


def _names(items: list[str], limit: int = 6) -> str:
    return ", ".join(items[:limit]) + (f" and {len(items) - limit} more" if len(items) > limit else "")


def breakdown(prep: Prep | None) -> str:
    """What is done, what is left and what went badly, chapter by chapter."""
    if prep is None or len(prep.chapters) < 1:
        return ""
    lines = []
    not_started = prep.with_status("not_started")
    weak = prep.with_status("weak")
    unfinished = prep.with_status("in_progress")
    covered = prep.with_status("covered")
    if not_started:
        lines.append("Not started: " + _names([c.title for c in not_started]) + ".")
    if weak:
        lines.append(f"Needs work (under {round(100 * WEAK_BELOW)}% right): "
                     + _names([f"{c.title} ({c.right} of {c.seen} right)" for c in weak]) + ".")
    if unfinished:
        lines.append("Still to finish: " + _names([f"{c.title} ({c.seen} of {c.total} tried)" for c in unfinished]) + ".")
    if covered:
        lines.append("Done and going well: " + _names([c.title for c in covered]) + ".")
    return " ".join(lines)


def compose(
    kind: str, recipient: str, child: str, event: sqlite3.Row, prep: Prep | None, days_left: int,
) -> tuple[str, str]:
    name = event["title"]
    dates = nice_date(event["start_date"]) + (
        f" to {nice_date(event['end_date'])}" if event["end_date"] != event["start_date"] else "")
    topics = ""  # the chapters are listed, with how each is going, in prep_line()
    subject = f" ({prep.subject_name})" if prep and prep.subject_name else ""
    ahead = round(100 * required_coverage(days_left))
    if recipient == "parent":
        if kind == "exam_soon":
            return (f"{child}'s {name} is {when(days_left)}",
                    f"{name}{subject} starts {dates}.{topics} {prep_line(prep)}")
        if kind == "low_preparation":
            return (f"{child} may need more practice for {name}",
                    f"{name}{subject} is {when(days_left)} ({dates}).{topics} {prep_line(prep)} "
                    f"By now about {ahead}% of the questions should have been tried. A short round each day will help.")
        return (f"{child} hasn't practised for {name} in {QUIET_DAYS} days",
                f"{name}{subject} is {when(days_left)} ({dates}).{topics} {prep_line(prep)} "
                f"There has been no practice on these topics for {QUIET_DAYS} days or more.")
    # a child gets one short, friendly line; the parent's version above keeps the numbers
    if kind == "exam_soon":
        return (f"{name} is {when(days_left)}", "A quick round of 10 questions will help you get ready.")
    if kind == "low_preparation":
        return (f"Getting ready for {name}", f"It is {when(days_left)}. Try a quick round of 10 questions today.")
    return (f"Time to practise for {name}", "It has been a few days. Ten questions is a good start.")


# ---- making alerts -------------------------------------------------------------------------------------

def generate_alerts(
    conn: sqlite3.Connection, bank: QuestionBank, approved: set[str], today: date, *,
    parent_id: int | None = None, student_id: int | None = None,
) -> list[int]:
    """Raise whatever is due today for one parent's children, one child, or everyone. Safe to call as
    often as you like: an alert is only made once. Returns the ids of the alerts made now."""
    if student_id is not None:
        kids = conn.execute("SELECT * FROM students WHERE id = ? AND parent_id IS NOT NULL", (student_id,)).fetchall()
    elif parent_id is not None:
        kids = conn.execute("SELECT * FROM students WHERE parent_id = ?", (parent_id,)).fetchall()
    else:
        kids = conn.execute("SELECT * FROM students WHERE parent_id IS NOT NULL").fetchall()
    made: list[int] = []
    now = datetime.now().isoformat(timespec="seconds")
    for kid in kids:
        for ev in events_for_student(conn, kid):
            if ev["kind"] != "exam":
                continue
            days_left = (date.fromisoformat(ev["start_date"]) - today).days
            if days_left < 0 or days_left > max(WINDOW_DAYS, max(MILESTONES)):
                continue  # already started, or too far off
            if is_quiet(conn, ev["id"], today):
                continue
            plan: list[tuple[str, str]] = []  # (kind, day)
            if days_left <= max(MILESTONES):
                milestone = min(m for m in MILESTONES if m >= days_left)
                due = date.fromisoformat(ev["start_date"]) - timedelta(days=milestone)
                plan.append(("exam_soon", due.isoformat()))
            prep = prepare(conn, bank, approved, kid, ev, today)
            if prep is not None and days_left <= WINDOW_DAYS and not prep.ready:
                behind = (
                    prep.coverage < required_coverage(days_left)
                    or (prep.seen >= 5 and prep.accuracy < MIN_ACCURACY)
                    or bool(prep.with_status("weak"))
                    or (days_left <= max(MILESTONES) and bool(prep.with_status("not_started")))
                )
                if prep.recent == 0:
                    plan.append(("no_practice", today.isoformat()))
                elif behind:
                    plan.append(("low_preparation", today.isoformat()))
            for kind, day in plan:
                if kind != "exam_soon":
                    cutoff = (today - timedelta(days=NAG_GAP_DAYS - 1)).isoformat()
                    recent_nag = conn.execute(
                        "SELECT 1 FROM alerts WHERE event_id = ? AND student_id = ? AND kind IN"
                        " ('low_preparation', 'no_practice') AND day >= ? LIMIT 1", (ev["id"], kid["id"], cutoff),
                    ).fetchone()
                    if recent_nag:
                        continue
                for recipient in ("parent", "child"):
                    title, body = compose(kind, recipient, kid["first_name"], ev, prep, days_left)
                    cur = conn.execute(
                        "INSERT OR IGNORE INTO alerts (event_id, student_id, recipient, kind, day, title, body,"
                        " created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (ev["id"], kid["id"], recipient, kind, day, title, body, now),
                    )
                    if cur.rowcount:
                        made.append(cur.lastrowid)
    return made


def visible_alerts(
    conn: sqlite3.Connection, today: date, *, recipient: str, parent_id: int | None = None,
    student_id: int | None = None, include_read: bool = False, history_days: int | None = None,
) -> list[dict[str, Any]]:
    """Alerts to show on login: not read, exam not over, reminders not snoozed or turned off.

    With history_days, the list is every alert of that many past days, read or not, whatever the exam date.
    """
    if history_days:
        where = "a.recipient = ? AND a.created_at >= ?"
        args: list[Any] = [recipient, (today - timedelta(days=history_days)).isoformat()]
        include_read = True
    else:
        where = "a.recipient = ? AND e.end_date >= ?"
        args = [recipient, today.isoformat()]
    if recipient == "parent":
        where += " AND s.parent_id = ?"
        args.append(parent_id)
    else:
        where += " AND a.student_id = ?"
        args.append(student_id)
    if not include_read:
        where += " AND a.read_at IS NULL"
    rows = conn.execute(
        f"SELECT a.*, s.first_name AS child_name, e.title AS event_title, e.start_date AS event_start, e.chapter_keys AS event_chapters"
        f" FROM alerts a JOIN calendar_events e ON e.id = a.event_id JOIN students s ON s.id = a.student_id"
        f" WHERE {where} ORDER BY a.id DESC LIMIT 50", args,
    ).fetchall()
    out = []
    for r in rows:
        if not history_days and mute_state(conn, r["event_id"], today)["state"] != "on":
            continue
        out.append({
            "id": r["id"], "kind": r["kind"], "title": r["title"], "body": r["body"], "read": r["read_at"] is not None,
            "created_at": r["created_at"], "event_id": r["event_id"], "event_title": r["event_title"],
            "event_start": r["event_start"], "child_name": r["child_name"],
            "chapter_keys": json.loads(r["event_chapters"]) if r["event_chapters"] else [],
        })
    if recipient == "child":
        # one line per exam: the most pressing reminder for it (not practised, then behind, then coming up), still unread if any was
        urgency = {"no_practice": 3, "low_preparation": 2, "exam_soon": 1}
        best: dict[int, dict[str, Any]] = {}
        unread: set[int] = set()
        for a in out:
            if not a["read"]:
                unread.add(a["event_id"])
            cur = best.get(a["event_id"])
            if cur is None or (urgency.get(a["kind"], 0), a["id"]) > (urgency.get(cur["kind"], 0), cur["id"]):
                best[a["event_id"]] = a
        out = sorted((dict(a, read=a["event_id"] not in unread) for a in best.values()), key=lambda a: -a["id"])
    return out


# ---- links in emails ------------------------------------------------------------------------------------

def load_secret(path: Path) -> bytes:
    """The key that signs the snooze links. Made once, readable only by this user."""
    if path.is_file():
        data = path.read_bytes()
        if len(data) >= 32:
            return data
    path.parent.mkdir(parents=True, exist_ok=True)
    key = os.urandom(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(key)
    return key


def make_token(secret: bytes, event_id: int, parent_id: int, expires: date) -> str:
    payload = f"{event_id}.{parent_id}.{expires.isoformat()}"
    sig = hmac.new(secret, payload.encode(), hashlib.sha256).hexdigest()[:32]
    return base64.urlsafe_b64encode(payload.encode()).decode().rstrip("=") + "." + sig


def read_token(secret: bytes, token: str) -> tuple[int, int, date] | None:
    """(event id, parent id, last valid day) if the link is genuine, else None."""
    try:
        encoded, sig = token.split(".", 1)
        payload = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode()
        good = hmac.new(secret, payload.encode(), hashlib.sha256).hexdigest()[:32]
        if not hmac.compare_digest(sig, good):
            return None
        event_id, parent_id, expires = payload.split(".")
        return int(event_id), int(parent_id), date.fromisoformat(expires)
    except (ValueError, UnicodeDecodeError, TypeError):
        return None


def manage_link(public_url: str, secret: bytes, event: Any) -> str:
    """The link that opens the snooze / turn-off page for one exam (event needs id, parent_id, end_date)."""
    expires = date.fromisoformat(event["end_date"]) + timedelta(days=1)
    return f"{public_url}/alert-action/?t={make_token(secret, event['id'], event['parent_id'], expires)}"


# ---- sending --------------------------------------------------------------------------------------------

def deliver(
    conn: sqlite3.Connection, *, public_url: str, secret: bytes, mail: Any, whatsapp: Any, today: date,
) -> dict[str, Any]:
    """Email and WhatsApp the parent about alerts raised in the last two days that weren't sent yet.
    A message that fails is left to try again on the next run."""
    since = (datetime.now() - timedelta(days=2)).isoformat(timespec="seconds")
    rows = conn.execute(
        "SELECT a.id, a.title, a.body, a.event_id, s.first_name AS child, p.email, p.phone, p.notify_email,"
        " p.notify_whatsapp, e.id AS eid, e.parent_id, e.end_date FROM alerts a"
        " JOIN students s ON s.id = a.student_id JOIN parents p ON p.id = s.parent_id"
        " JOIN calendar_events e ON e.id = a.event_id"
        " WHERE a.recipient = 'parent' AND a.created_at >= ? AND e.end_date >= ? ORDER BY a.id",
        (since, today.isoformat()),
    ).fetchall()
    result: dict[str, Any] = {"email": 0, "whatsapp": 0, "failed": []}
    for r in rows:
        if is_quiet(conn, r["event_id"], today):
            continue
        link = manage_link(public_url, secret, {"id": r["eid"], "parent_id": r["parent_id"], "end_date": r["end_date"]})
        text = f"{r['body']}\n\nSnooze or turn off reminders for this exam: {link}"
        channels = []
        if r["notify_email"] and mail.configured:
            channels.append(("email", lambda: mail.send(r["email"], r["title"], f"{r['body']}\n\n"
                             f"Snooze or turn off reminders for this exam:\n{link}\n\n— OwlMate")))
        if r["notify_whatsapp"] and r["phone"] and whatsapp.configured:
            channels.append(("whatsapp", lambda: whatsapp.send(r["phone"], f"{r['title']}\n{text}")))
        for channel, send in channels:
            if conn.execute("SELECT 1 FROM reminder_log WHERE alert_id = ? AND channel = ?", (r["id"], channel)).fetchone():
                continue
            try:
                send()
            except Exception as exc:  # noqa: BLE001  (a failed send must never stop the others)
                result["failed"].append(f"{channel}: {exc}")
                continue
            conn.execute("INSERT INTO reminder_log (alert_id, channel, sent_at) VALUES (?, ?, ?)",
                         (r["id"], channel, datetime.now().isoformat(timespec="seconds")))
            result[channel] += 1
    return result


def kind_label(kind: str) -> str:
    return KIND_NAMES.get(kind, kind)
