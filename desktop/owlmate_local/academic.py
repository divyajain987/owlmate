"""The academic calendar: checking what a parent types, and reading an uploaded calendar file.

A parent adds exams, holidays and other dates for a child (or for every child). The Study plan page shows
them to the student read-only. Nothing here touches the database.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date
from typing import Any

from .qbank import SUBJECT_NAMES

KINDS = ("exam", "holiday", "event")
KIND_NAMES = {"exam": "Exam", "holiday": "Holiday", "event": "Other date"}
MAX_TITLE = 120
MAX_NOTES = 500
MAX_SPAN_DAYS = 366
MAX_EVENTS_PER_PARENT = 1000
MAX_IMPORT_ROWS = 500
MAX_IMPORT_CHARS = 100_000

_KIND_WORDS = {
    "exam": "exam", "exams": "exam", "test": "exam", "tests": "exam", "examination": "exam", "unit test": "exam",
    "holiday": "holiday", "holidays": "holiday", "vacation": "holiday", "break": "holiday", "leave": "holiday",
    "event": "event", "events": "event", "other": "event", "activity": "event", "function": "event",
}
_SUBJECT_WORDS = {
    **{name.lower(): slug for slug, name in SUBJECT_NAMES.items()},
    **{slug: slug for slug in SUBJECT_NAMES},
    "math": "maths", "mathematics": "maths", "social studies": "social-science", "social": "social-science",
    "sst": "social-science", "sci": "science", "eng": "english",
}
_DMY = re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})$")


class EventError(ValueError):
    """Something a parent typed isn't valid. `field` says which box it belongs to."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field
        self.message = message


def parse_date(value: Any, field: str = "date") -> date:
    """2026-03-05 or 05/03/2026 (day first, as written in India)."""
    text = str(value or "").strip()
    try:
        if m := _DMY.match(text):
            d = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        else:
            d = date.fromisoformat(text)
    except ValueError:
        raise EventError(field, f"“{text}” isn't a date. Use day/month/year, like 05/03/2026.") from None
    if not 2000 <= d.year <= 2100:
        raise EventError(field, "That year looks wrong.")
    return d


def subject_slug(value: Any, field: str = "subject") -> str | None:
    text = str(value or "").strip().lower()
    if not text:
        return None
    slug = _SUBJECT_WORDS.get(text)
    if slug is None:
        raise EventError(field, f"“{value}” isn't one of the subjects: " + ", ".join(SUBJECT_NAMES.values()) + ".")
    return slug


def kind_slug(value: Any, field: str = "kind") -> str:
    text = str(value or "").strip().lower()
    slug = _KIND_WORDS.get(text) or (text if text in KINDS else None)
    if slug is None:
        raise EventError(field, "Choose Exam, Holiday or Other date.")
    return slug


def clean_event(raw: dict[str, Any]) -> dict[str, Any]:
    """Check one event's boxes and return them tidied: ISO dates, a known subject, short text."""
    kind = kind_slug(raw.get("kind"))
    title = " ".join(str(raw.get("title") or "").split())
    if not title:
        raise EventError("title", "Give it a name, such as “Half-yearly exam” or “Diwali break”.")
    if len(title) > MAX_TITLE:
        raise EventError("title", f"Keep the name under {MAX_TITLE} characters.")
    start = parse_date(raw.get("start_date"), "start_date")
    end = parse_date(raw.get("end_date") or raw.get("start_date"), "end_date")
    if end < start:
        raise EventError("end_date", "The last day can't be before the first day.")
    if (end - start).days >= MAX_SPAN_DAYS:
        raise EventError("end_date", "That is longer than a year.")
    notes = str(raw.get("notes") or "").strip()
    if len(notes) > MAX_NOTES:
        raise EventError("notes", f"Keep the notes under {MAX_NOTES} characters.")
    subject = subject_slug(raw.get("subject")) if kind == "exam" else None
    return {
        "kind": kind, "title": title, "start_date": start.isoformat(), "end_date": end.isoformat(),
        "subject": subject, "notes": notes or None,
    }


_HEADERS = {
    "date": "start_date", "start": "start_date", "start_date": "start_date", "from": "start_date",
    "end": "end_date", "end_date": "end_date", "to": "end_date", "till": "end_date",
    "type": "kind", "kind": "kind", "category": "kind",
    "title": "title", "name": "title", "event": "title", "description": "title",
    "subject": "subject", "notes": "notes", "note": "notes", "remarks": "notes",
}


def parse_csv(text: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Read a calendar from CSV text with a header row, such as:

        date,end_date,type,title,subject,notes
        15/10/2026,23/10/2026,holiday,Diwali break,,
        02/12/2026,,exam,Half-yearly Maths,Maths,Chapters 1 to 5

    Returns (events, problems). Each problem names the row, so a parent can fix the file and try again.
    """
    text = text.lstrip("\ufeff")
    if not text.strip():
        return [], [{"row": 0, "message": "The file is empty."}]
    if len(text) > MAX_IMPORT_CHARS:
        return [], [{"row": 0, "message": "That file is too big for a calendar (the limit is 100 KB)."}]
    first = text.splitlines()[0]
    delimiter = "\t" if first.count("\t") > first.count(",") else ";" if first.count(";") > first.count(",") else ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    try:
        header_row = next(reader)
    except StopIteration:
        return [], [{"row": 0, "message": "The file is empty."}]
    columns = [_HEADERS.get(h.strip().lower().replace(" ", "_")) for h in header_row]
    missing = [name for name in ("start_date", "kind", "title") if name not in columns]
    if missing:
        return [], [{
            "row": 1,
            "message": "The first row must name the columns. Needed: date, type, title. Optional: end_date, subject, notes.",
        }]
    events: list[dict[str, Any]] = []
    problems: list[dict[str, Any]] = []
    for n, cells in enumerate(reader, start=2):
        if not any(c.strip() for c in cells):
            continue
        if len(events) + len(problems) >= MAX_IMPORT_ROWS:
            problems.append({"row": n, "message": f"Only the first {MAX_IMPORT_ROWS} rows are read."})
            break
        raw = {name: cells[i] for i, name in enumerate(columns) if name and i < len(cells)}
        try:
            events.append(clean_event(raw))
        except EventError as exc:
            problems.append({"row": n, "message": exc.message})
    return events, problems
