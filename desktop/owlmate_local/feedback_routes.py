"""Feedback about the app itself: a parent or a child sends an idea, a problem or a question; the owner reads it, marks it
seen or done, and can write a reply that the sender sees. (Reports about a single question are separate: see reports.)"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from . import db

KINDS = {"problem": "Something is wrong", "idea": "An idea or a request", "question": "A question",
         "content": "About the questions or papers", "praise": "Something that works well"}
DAILY_LIMIT = 20


class FeedbackIn(BaseModel):
    kind: str = Field(pattern="^(problem|idea|question|praise|content)$")
    text: str = Field(min_length=5, max_length=2000)
    page: str = Field(default="", max_length=120)
    device: str = Field(default="", max_length=200)


class FeedbackEdit(BaseModel):
    status: str | None = Field(default=None, pattern="^(new|seen|done)$")
    owner_note: str | None = Field(default=None, max_length=1000)


def register(app: FastAPI, *, settings: Any, current_principal: Callable[..., tuple[str, sqlite3.Row]],
             current_admin: Callable[..., sqlite3.Row]) -> None:
    def mine(request: Request) -> tuple[str, sqlite3.Row]:
        role, row = current_principal(request)
        if role == "admin":
            raise HTTPException(403, "Feedback is sent by parents and students.")
        return role, row

    def clean(text: str) -> str:
        return text.replace("\r", "").strip()

    @app.get("/api/feedback/kinds")
    def feedback_kinds(request: Request) -> list[dict[str, str]]:
        mine(request)
        return [{"kind": k, "label": v} for k, v in KINDS.items()]

    @app.post("/api/feedback", status_code=201)
    def send_feedback(body: FeedbackIn, request: Request) -> dict[str, Any]:
        role, row = mine(request)
        text = clean(body.text)
        if len(text) < 5:
            raise HTTPException(422, {"message": "Write a little more, so we can understand.", "fields": {"text": "Write a little more."}})
        parent_id = row["id"] if role == "parent" else row["parent_id"]
        student_id = row["id"] if role == "child" else None
        since = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(timespec="seconds")
        with db.session(settings.db_path) as conn:
            who = ("student_id", student_id) if role == "child" else ("parent_id", parent_id)
            sent = conn.execute(f"SELECT COUNT(*) FROM app_feedback WHERE {who[0]} = ? AND author_role = ? AND created_at >= ?",
                                (who[1], role, since)).fetchone()[0]
            if sent >= DAILY_LIMIT:
                raise HTTPException(429, "That is a lot of feedback for one day. Thank you: please try again tomorrow.")
            cur = conn.execute(
                "INSERT INTO app_feedback (author_role, parent_id, student_id, kind, text, page, device, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (role, parent_id, student_id, body.kind, text, body.page.strip() or None, body.device.strip() or None, db.now()))
        return {"id": cur.lastrowid}

    @app.get("/api/feedback")
    def my_feedback(request: Request) -> list[dict[str, Any]]:
        role, row = mine(request)
        col = "student_id" if role == "child" else "parent_id"
        with db.session(settings.db_path) as conn:
            rows = conn.execute(f"SELECT * FROM app_feedback WHERE {col} = ? AND author_role = ? ORDER BY id DESC LIMIT 30", (row["id"], role)).fetchall()
        return [{"id": r["id"], "kind": r["kind"], "kind_name": KINDS[r["kind"]], "text": r["text"], "status": r["status"],
                 "reply": r["owner_note"], "created_at": r["created_at"]} for r in rows]

    def view(conn: sqlite3.Connection, r: sqlite3.Row) -> dict[str, Any]:
        parent = conn.execute("SELECT first_name, last_name, email FROM parents WHERE id = ?", (r["parent_id"],)).fetchone() if r["parent_id"] else None
        child = conn.execute("SELECT first_name, grade, school, board FROM students WHERE id = ?", (r["student_id"],)).fetchone() if r["student_id"] else None
        return {
            "id": r["id"], "kind": r["kind"], "kind_name": KINDS[r["kind"]], "text": r["text"], "status": r["status"], "reply": r["owner_note"],
            "page": r["page"], "device": r["device"], "created_at": r["created_at"], "author_role": r["author_role"],
            "parent_name": f"{parent['first_name']} {parent['last_name']}".strip() if parent else None,
            "parent_email": parent["email"] if parent else None,
            "child": {"name": child["first_name"], "grade": child["grade"], "school": child["school"], "board": child["board"]} if child else None,
        }

    @app.get("/api/admin/feedback")
    def admin_feedback(status: str = "new", _: sqlite3.Row = Depends(current_admin)) -> dict[str, Any]:
        if status not in ("new", "seen", "done", "all"):
            raise HTTPException(422, "Unknown status")
        with db.session(settings.db_path) as conn:
            counts = {s: n for s, n in conn.execute("SELECT status, COUNT(*) FROM app_feedback GROUP BY status")}
            rows = conn.execute("SELECT * FROM app_feedback" + ("" if status == "all" else " WHERE status = ?") + " ORDER BY id DESC LIMIT 200",
                                () if status == "all" else (status,)).fetchall()
            items = [view(conn, r) for r in rows]
        return {"counts": {s: counts.get(s, 0) for s in ("new", "seen", "done")}, "items": items}

    @app.patch("/api/admin/feedback/{feedback_id}")
    def edit_feedback(feedback_id: int, body: FeedbackEdit, _: sqlite3.Row = Depends(current_admin)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            r = conn.execute("SELECT * FROM app_feedback WHERE id = ?", (feedback_id,)).fetchone()
            if r is None:
                raise HTTPException(404, "No such feedback")
            status = body.status or r["status"]
            note = r["owner_note"] if body.owner_note is None else (body.owner_note.strip() or None)
            if body.owner_note is not None and note and status == "new":
                status = "seen"  # a reply means it has been read
            conn.execute("UPDATE app_feedback SET status = ?, owner_note = ?, updated_at = ? WHERE id = ?", (status, note, db.now(), feedback_id))
            return view(conn, conn.execute("SELECT * FROM app_feedback WHERE id = ?", (feedback_id,)).fetchone())
