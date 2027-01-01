"""The FastAPI app: JSON API under /api, the pages from desktop/web at /."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import re
import secrets
import sqlite3
from urllib.parse import urlsplit
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import academic, consent, db, paper_template, reminders, rewards
from . import students as st
from .ai import AiClient, ClaudeClient
from .config import Settings
from .grading import NotGradable, grade, grade_written
from .mailer import MailError, Mailer, SmtpMailer
from .qbank import (
    PENDING_REVIEW, PRACTICE_TYPES, QTYPE_GROUPS, SUBJECT_NAMES, WRITTEN_TYPES, Approved, QuestionBank, chapter_key,
    is_draft, load_bank, question_group,
    public_question,
)
from .topics import MAX_TEXT_CHARS, match_across, match_topics
from .whatsapp import TwilioWhatsApp, WhatsApp

# What a student can mark a question with. "incorrect" is not set directly: it comes with a written report.
MARKS = ("important", "revisit", "favourite", "dont_know", "out_of_syllabus", "incorrect")
DIFFICULTIES = ("easy", "medium", "hard")
WEAK_BELOW = 0.6  # a sub-topic is "weak" when under 60% of its questions were last answered right


class NewRound(BaseModel):
    chapter_key: str | None = None  # one chapter (older clients); chapter_keys is the general form
    chapter_keys: list[str] | None = Field(default=None, max_length=60)
    kind: Literal["chapter", "retry_wrong"] = "chapter"
    from_round_id: int | None = None  # required for retry_wrong
    difficulty: Literal["any", "easy", "medium", "hard"] = "any"
    # objective = multiple choice and true/false; short = short answer and fill in the blank; long = long answer
    qtype: Literal["all", "objective", "short", "long"] = "all"
    count: int | None = Field(default=None, ge=1, le=100)  # how many questions; None = every one


class TopicsMatchIn(BaseModel):
    subject: str = Field(max_length=30)
    text: str = Field(max_length=MAX_TEXT_CHARS)


class ReportIn(BaseModel):
    text: str = Field(max_length=2000)
    round_id: int | None = None  # the practice round the student was in, so the owner sees what they had chosen


class DecideReportIn(BaseModel):
    decision: Literal["accepted", "rejected"]
    note: str = Field(default="", max_length=1000)


class EventIn(BaseModel):
    kind: str = Field(max_length=20)
    title: str = Field(max_length=300)
    start_date: str = Field(max_length=20)
    end_date: str | None = Field(default=None, max_length=20)
    student_id: int | None = None  # None: every one of this parent's children
    subject: str | None = Field(default=None, max_length=40)
    chapter_keys: list[str] | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=2000)
    syllabus_text: str | None = Field(default=None, max_length=MAX_TEXT_CHARS)
    syllabus_unmatched: list[str] | None = Field(default=None, max_length=30)


class AccessIn(BaseModel):
    agreed: list[str] = Field(max_length=10)  # ids of the consent boxes the parent ticked


class AccessDecisionIn(BaseModel):
    action: Literal["approve", "deny", "revoke"]
    note: str = Field(default="", max_length=500)


class SyllabusMatchIn(BaseModel):
    text: str = Field(max_length=MAX_TEXT_CHARS)
    subject: str | None = Field(default=None, max_length=40)
    student_id: int | None = None


class ImportIn(BaseModel):
    text: str = Field(max_length=academic.MAX_IMPORT_CHARS + 1000)
    student_id: int | None = None
    dry_run: bool = True


class MuteIn(BaseModel):
    action: Literal["snooze_1", "snooze_3", "snooze_7", "disable", "enable"]


class NotifyPrefsIn(BaseModel):
    phone: str | None = Field(default=None, max_length=30)
    notify_email: bool = True
    notify_whatsapp: bool = False


class AnswerIn(BaseModel):
    question_id: str
    chosen: str = Field(min_length=1, max_length=1)


class WrittenIn(BaseModel):
    question_id: str
    text: str = Field(default="", max_length=4000)  # may be empty: "I don't know" is allowed
    on_paper: bool = False  # written on paper (Hindi and Sanskrit are hard to type on a phone): the child marks it themself


class WrittenMarkIn(BaseModel):
    question_id: str
    awarded: float = Field(ge=0, le=100)  # the marks the student gives themself, after seeing the model answer


class ParentLogin(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=st.MAX_PASSWORD)


class ChildLogin(BaseModel):
    username: str = Field(max_length=60)
    password: str = Field(max_length=st.MAX_PASSWORD)


class EmailOnly(BaseModel):
    email: str = Field(max_length=254)


class VerifyIn(BaseModel):
    email: str = Field(max_length=254)
    code: str = Field(max_length=12)


class ResetIn(BaseModel):
    email: str = Field(max_length=254)
    code: str = Field(max_length=12)
    password: str = Field(max_length=st.MAX_PASSWORD)
    password_confirm: str = Field(max_length=st.MAX_PASSWORD)


class ChildLoginIn(BaseModel):
    username: str = Field(max_length=60)
    password: str = Field(max_length=st.MAX_PASSWORD)
    password_confirm: str = Field(max_length=st.MAX_PASSWORD)
    parent_password: str = Field(max_length=st.MAX_PASSWORD)  # the parent proves it's them again


class LinkIn(BaseModel):
    title: str = Field(max_length=200)
    url: str = Field(max_length=2000)
    grade: int | None = None
    subject: str | None = None
    chapter_no: int | None = None
    notes: str = Field(default="", max_length=1000)


class DecisionIn(BaseModel):
    decision: Literal["approve", "reject", "reset"]


class EmailChangeIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=st.MAX_PASSWORD)  # the parent proves it's them


class CodeIn(BaseModel):
    code: str = Field(max_length=12)


class DeleteChildIn(BaseModel):
    parent_password: str = Field(max_length=st.MAX_PASSWORD)
    confirm_name: str = Field(max_length=100)  # the child's first name, typed to be sure


NOT_BUILT_PAGE = """<!doctype html><meta charset="utf-8"><title>OwlMate</title>
<body style="font:16px system-ui;max-width:34rem;margin:4rem auto;padding:0 1rem;line-height:1.5">
<h1>🦉 OwlMate</h1>
<p>The screens haven't been built yet. In a terminal, run:</p>
<pre style="background:#f1f5f9;padding:1rem;border-radius:8px">cd desktop/ui
npm install
npm run build</pre>
<p>Then restart OwlMate. (Needs Node 22 or newer, only for this one step.)</p>"""

LIBRARY_KINDS = {
    "textbook": "Textbook", "question_paper": "Question paper", "worksheet": "Worksheet",
    "notes": "Notes", "link": "Link",
}
MIN_TEXT_PER_PAGE = 40  # fewer characters per page than this and a PDF is probably scanned pictures

BAD_CODE = "That code isn't right or has expired. Ask for a new one."
NO_MAIL = "Email isn't set up yet, so codes can't be sent. See desktop/README.md, 'Email setup'."


def daily_activity(stamps: list[str], days: int) -> list[dict[str, Any]]:
    """Answers per local calendar day for the last `days` days, oldest first, zeros included."""
    counts: dict[str, int] = defaultdict(int)
    for stamp in stamps:
        counts[datetime.fromisoformat(stamp).astimezone().date().isoformat()] += 1
    today = datetime.now().astimezone().date()
    out = []
    for i in range(days - 1, -1, -1):
        day = (today - timedelta(days=i)).isoformat()
        out.append({"date": day, "answers": counts.get(day, 0)})
    return out


def create_app(
    settings: Settings | None = None, mailer: Mailer | None = None, whatsapp: WhatsApp | None = None,
    ai: AiClient | None = None,
) -> FastAPI:
    settings = settings or Settings.from_env()
    db.migrate(settings.db_path)
    state: dict[str, QuestionBank] = {"bank": load_bank(settings.data_dir, settings.schema_path, settings.kb_dir)}
    limiter = st.AttemptLimiter()
    mail: Mailer = mailer or SmtpMailer(settings.smtp)
    chat: WhatsApp = whatsapp or TwilioWhatsApp(settings.whatsapp)
    keys: dict[str, bytes] = {}

    app = FastAPI(title="OwlMate (local)", docs_url="/api/docs", openapi_url="/api/openapi.json")

    @app.middleware("http")
    async def no_stale_pages(request, call_next):
        # Local and tiny: always revalidate, so an updated app.js is used straight after a restart.
        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-cache")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")  # never guess a file's type
        return response

    def bank() -> QuestionBank:
        return state["bank"]

    def review_state(conn: sqlite3.Connection) -> tuple[dict[str, str], set[str]]:
        """(decision by question id, ids whose approval no longer counts because the question changed)."""
        decided: dict[str, str] = {}
        stale: set[str] = set()
        for r in conn.execute("SELECT question_id, status, content_hash FROM question_reviews"):
            current = bank().hashes.get(r["question_id"])
            if current is None:
                continue  # the question has been removed from the bank
            if current == r["content_hash"]:
                decided[r["question_id"]] = r["status"]
            else:
                stale.add(r["question_id"])
        return decided, stale

    def bulk_ids(conn: sqlite3.Connection) -> set[str]:
        """Approved questions whose approval was made in bulk, not one at a time."""
        out: set[str] = set()
        for r in conn.execute("SELECT question_id, content_hash FROM question_reviews WHERE status = 'approved' AND method = 'bulk'"):
            if bank().hashes.get(r["question_id"]) == r["content_hash"]:
                out.add(r["question_id"])
        return out

    def approved_ids(conn: sqlite3.Connection) -> Approved:
        """Approved drafts, carrying `withheld`: questions the owner took out of practice after accepting a
        student's report. A withheld question comes back by itself if its text is edited."""
        ids = Approved(qid for qid, status in review_state(conn)[0].items() if status == "approved")
        ids.withheld = frozenset(
            r["question_id"] for r in conn.execute("SELECT question_id, content_hash FROM question_withheld")
            if bank().hashes.get(r["question_id"]) == r["content_hash"]
        )
        return ids

    # ---- who is logged in --------------------------------------------------------------------
    # Two kinds of session: "parent" and "child". Every page asks for the kind it is for, so a
    # child's session is refused by every parent page (and the other way round).

    def start_session(
        conn: sqlite3.Connection, response: Response, *, parent_id: int | None = None,
        student_id: int | None = None, admin_id: int | None = None,
    ) -> None:
        token, hashed = st.new_session_token()
        stamp = db.now()
        role = "admin" if admin_id else "parent" if parent_id else "child"
        conn.execute(
            "INSERT INTO sessions (token_hash, role, parent_id, student_id, admin_id, created_at, last_seen)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (hashed, role, parent_id, student_id, admin_id, stamp, stamp),
        )
        response.set_cookie(
            st.SESSION_COOKIE, token, httponly=True, samesite="strict", path="/",
            max_age=st.SESSION_HOURS * 3600,
        )

    def current_principal(request: Request) -> tuple[str, sqlite3.Row]:
        token = request.cookies.get(st.SESSION_COOKIE)
        if not token:
            raise HTTPException(401, "Please log in")
        now = datetime.now(timezone.utc)
        too_old = st.iso(now - timedelta(hours=st.SESSION_HOURS))
        idle = st.iso(now - timedelta(minutes=st.PARENT_IDLE_MINUTES))
        found: tuple[str, sqlite3.Row] | None = None
        with db.session(settings.db_path) as conn:
            conn.execute("DELETE FROM sessions WHERE created_at < ?", (too_old,))
            conn.execute(
                "DELETE FROM sessions WHERE role IN ('parent', 'admin') AND last_seen < ?", (idle,)
            )
            sess = conn.execute(
                "SELECT * FROM sessions WHERE token_hash = ?", (st.token_hash(token),)
            ).fetchone()
            if sess is not None and sess["role"] == "parent":
                row = conn.execute(
                    "SELECT * FROM parents WHERE id = ? AND email_verified_at IS NOT NULL",
                    (sess["parent_id"],),
                ).fetchone()
                if row is not None:
                    conn.execute(
                        "UPDATE sessions SET last_seen = ? WHERE token_hash = ?",
                        (st.iso(now), sess["token_hash"]),
                    )
                    found = ("parent", row)
            elif sess is not None and sess["role"] == "admin":
                row = conn.execute("SELECT * FROM admins WHERE id = ?", (sess["admin_id"],)).fetchone()
                if row is not None:
                    conn.execute(
                        "UPDATE sessions SET last_seen = ? WHERE token_hash = ?",
                        (st.iso(now), sess["token_hash"]),
                    )
                    found = ("admin", row)
            elif sess is not None:
                row = conn.execute("SELECT * FROM students WHERE id = ?", (sess["student_id"],)).fetchone()
                if row is not None:
                    found = ("child", row)
        if found is None:
            raise HTTPException(401, "Please log in")
        return found

    def current_parent(request: Request) -> sqlite3.Row:
        role, row = current_principal(request)
        if role != "parent":
            raise HTTPException(403, "This page is for parents.")
        return row

    def current_admin(request: Request) -> sqlite3.Row:
        role, row = current_principal(request)
        if role != "admin":
            raise HTTPException(403, "This page is for the app owner.")
        return row

    def current_child(request: Request) -> sqlite3.Row:
        role, row = current_principal(request)
        if role != "child":
            raise HTTPException(403, "This page is for students. Log in as a student to practise.")
        return row

    # ---- rounds ------------------------------------------------------------------------------

    def get_round(conn: sqlite3.Connection, round_id: int, student: sqlite3.Row) -> sqlite3.Row:
        row = conn.execute(
            "SELECT * FROM rounds WHERE id = ? AND student_id = ?", (round_id, student["id"])
        ).fetchone()
        if row is None:  # also when it belongs to another student: don't reveal it exists
            raise HTTPException(404, "No such round")
        return row

    def round_results(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
        answers = {
            a["question_id"]: a
            for a in conn.execute("SELECT * FROM answers WHERE round_id = ?", (row["id"],))
        }
        written = {
            w["question_id"]: w
            for w in conn.execute("SELECT * FROM written_answers WHERE round_id = ?", (row["id"],))
        }
        items = []
        for qid in json.loads(row["question_ids"]):
            q = bank().questions.get(qid)
            if q is None:  # removed from the bank since this round was played
                continue
            a = answers.get(qid)
            w = written.get(qid)
            items.append(
                {
                    **public_question(q),
                    "chosen": a["chosen"] if a else None,
                    "is_correct": bool(a["is_correct"]) if a else None,
                    "correct_answer": q["correct_answer"],
                    "explanation": q["explanation"],
                    "marking_rubric": q.get("marking_rubric") or [] if q["type"] in WRITTEN_TYPES else None,
                    "written": ({"text": w["answer_text"], "awarded": w["awarded"], "marks": w["max_marks"]}
                                if w is not None and a is not None else None),
                }
            )
        marks: dict[str, list[str]] = defaultdict(list)
        if row["student_id"] is not None:
            for m in conn.execute(
                "SELECT question_id, mark FROM question_marks WHERE student_id = ? ORDER BY mark",
                (row["student_id"],),
            ):
                marks[m["question_id"]].append(m["mark"])
        for item in items:  # (item["marks"] is how many points the question is worth)
            item["my_marks"] = marks.get(item["id"], [])
        correct = sum(1 for i in items if i["is_correct"])
        ch = bank().chapter(row["chapter_key"])
        scope = json.loads(row["scope"]) if row["scope"] else None
        if scope:  # a round over several chapters: one label for all of them
            chapter_info: dict[str, Any] = {
                "key": "custom", "title": scope["label"], "subject": scope["subject"],
                "chapters": scope["chapters"], "difficulty": scope["difficulty"], "qtype": scope.get("qtype", "all"),
                "count": scope.get("count"),
            }
        else:
            chapter_info = ch.summary(approved_ids(conn)) if ch else {"key": row["chapter_key"], "title": row["chapter_key"]}
        return {
            "round_id": row["id"],
            "chapter": chapter_info,
            "kind": row["kind"],
            "started_at": row["started_at"],
            "finished_at": row["finished_at"],
            "total": len(items),
            "answered": sum(1 for i in items if i["chosen"] is not None),
            "correct": correct,
            "percent": round(100 * correct / len(items)) if items else 0,
            "to_retry": sum(1 for i in items if not i["is_correct"]),
            "items": items,
        }

    # ---- API: health and question bank -------------------------------------------------------

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "ok": True,
            "chapters": len(bank().chapters),
            "questions": len(bank().questions),
            "problems": bank().problems,
            "email_configured": mail.configured,
        }

    @app.post("/api/reload")
    def reload_bank() -> dict[str, Any]:
        """Re-read data/ after adding or editing chapter files, without restarting."""
        state["bank"] = load_bank(settings.data_dir, settings.schema_path, settings.kb_dir)
        return health()

    # ---- API: parent registration, email codes, login ---------------------------------------

    def parent_by_email(conn: sqlite3.Connection, email: str) -> sqlite3.Row | None:
        return conn.execute("SELECT * FROM parents WHERE email = ?", (email,)).fetchone()

    def issue_code(conn: sqlite3.Connection, parent_id: int, purpose: str) -> str:
        """Make a new code, replacing any earlier unused one. Returns the code to email."""
        code, salt = st.new_code(), secrets.token_hex(8)
        stamp = db.now()
        conn.execute(
            "UPDATE email_codes SET used_at = ? WHERE parent_id = ? AND purpose = ? AND used_at IS NULL",
            (stamp, parent_id, purpose),
        )
        conn.execute(
            "INSERT INTO email_codes (parent_id, purpose, salt, code_hash, created_at, expires_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (parent_id, purpose, salt, st.hash_code(code, salt), stamp, st.code_expiry()),
        )
        return code

    def resend_wait(conn: sqlite3.Connection, parent_id: int, purpose: str) -> int:
        """Seconds until another code may be sent (0 = now)."""
        row = conn.execute(
            "SELECT created_at FROM email_codes WHERE parent_id = ? AND purpose = ?"
            " ORDER BY id DESC LIMIT 1",
            (parent_id, purpose),
        ).fetchone()
        if row is None:
            return 0
        age = st.seconds_since(row["created_at"])
        return int(st.RESEND_SECONDS - age) + 1 if age < st.RESEND_SECONDS else 0

    def redeem_code(conn: sqlite3.Connection, parent_id: int, purpose: str, code: str) -> str | None:
        """Check a typed code. Returns an error message, or None when it was right (and is now used).
        Wrong guesses are counted and committed, so the caller must raise only after the
        transaction ends."""
        row = conn.execute(
            "SELECT * FROM email_codes WHERE parent_id = ? AND purpose = ? AND used_at IS NULL"
            " ORDER BY id DESC LIMIT 1",
            (parent_id, purpose),
        ).fetchone()
        if row is None or st.is_expired(row["expires_at"]):
            return BAD_CODE
        if row["attempts"] >= st.CODE_MAX_GUESSES:
            return "Too many wrong tries. Ask for a new code."
        if not st.check_code(code, row["salt"], row["code_hash"]):
            conn.execute("UPDATE email_codes SET attempts = attempts + 1 WHERE id = ?", (row["id"],))
            return BAD_CODE
        conn.execute("UPDATE email_codes SET used_at = ? WHERE id = ?", (db.now(), row["id"]))
        return None

    def send_code(email: str, first_name: str, purpose: str, code: str) -> None:
        subject, body = st.email_text(purpose, first_name, code)
        try:
            mail.send(email, subject, body)
        except MailError as exc:
            raise HTTPException(502, str(exc)) from exc

    def require_mail() -> None:
        if not mail.configured:
            raise HTTPException(503, NO_MAIL)

    def parent_session_info(row: sqlite3.Row) -> dict[str, Any]:
        return {"role": "parent", "profile": st.public_parent(row)}

    def child_session_info(row: sqlite3.Row) -> dict[str, Any]:
        return {"role": "child", "profile": st.public_child(row)}

    def admin_session_info(row: sqlite3.Row) -> dict[str, Any]:
        return {"role": "admin", "profile": st.public_admin(row)}

    @app.post("/api/parents", status_code=201)
    def register_parent(body: dict[str, Any]) -> dict[str, Any]:
        """Create the parent account (not yet usable) and email a code to confirm the address."""
        require_mail()
        values, errors = st.validate_parent(body)
        if errors:
            raise HTTPException(422, {"message": "Please fix the highlighted fields.", "fields": errors})
        code: str | None = None
        with db.session(settings.db_path) as conn:
            existing = parent_by_email(conn, values["email"])
            if existing is not None and existing["email_verified_at"]:
                raise HTTPException(409, {
                    "message": "That email is already registered.",
                    "fields": {"email": "That email is already registered. Please log in instead."},
                })
            columns = (values["first_name"], values["last_name"], st.hash_password(values["password"]))
            if existing is None:
                cur = conn.execute(
                    "INSERT INTO parents (first_name, last_name, password_hash, email, created_at)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (*columns, values["email"], db.now()),
                )
                parent_id = cur.lastrowid
            else:  # an earlier, never-confirmed attempt with this email: replace its details
                parent_id = existing["id"]
                conn.execute(
                    "UPDATE parents SET first_name = ?, last_name = ?, password_hash = ? WHERE id = ?",
                    (*columns, parent_id),
                )
            if resend_wait(conn, parent_id, "verify") == 0:
                code = issue_code(conn, parent_id, "verify")
        if code:
            send_code(values["email"], values["first_name"], "verify", code)
        return {"pending_verification": True, "email": values["email"]}

    @app.post("/api/verify")
    def verify(body: VerifyIn, response: Response) -> dict[str, Any]:
        """Confirm the parent's email with the emailed code, and log in."""
        email = st.normalise_email(body.email)
        error: str | None = BAD_CODE
        info = None
        with db.session(settings.db_path) as conn:
            row = parent_by_email(conn, email)
            if row is not None and not row["email_verified_at"]:
                error = redeem_code(conn, row["id"], "verify", body.code)
                if error is None:
                    conn.execute(
                        "UPDATE parents SET email_verified_at = ? WHERE id = ?", (db.now(), row["id"])
                    )
                    start_session(conn, response, parent_id=row["id"])
                    info = parent_session_info(parent_by_email(conn, email))
        if error:
            raise HTTPException(400, error)
        return info

    @app.post("/api/verify/resend")
    def resend_verification(body: EmailOnly) -> dict[str, Any]:
        require_mail()
        email = st.normalise_email(body.email)
        code = None
        with db.session(settings.db_path) as conn:
            row = parent_by_email(conn, email)
            if row is not None and not row["email_verified_at"]:
                wait = resend_wait(conn, row["id"], "verify")
                if wait:
                    raise HTTPException(429, f"Please wait {wait} seconds before asking for another code.")
                code = issue_code(conn, row["id"], "verify")
        if code:
            send_code(email, row["first_name"], "verify", code)
        return {"ok": True}  # the same answer whether or not the email is registered

    @app.post("/api/session/parent")
    def parent_log_in(body: ParentLogin, response: Response) -> dict[str, Any]:
        email = st.normalise_email(body.email)
        key = f"parent:{email}"
        wait = limiter.wait_seconds(key)
        if wait:
            raise HTTPException(429, f"Too many wrong tries. Try again in {wait} seconds.")
        code = None
        with db.session(settings.db_path) as conn:
            row = parent_by_email(conn, email)
            right = st.check_password(body.password, row["password_hash"] if row else st.DUMMY_HASH)
            if row is None or not right:
                limiter.failed(key)
                raise HTTPException(401, "That email or password isn't right.")
            limiter.succeeded(key)
            if not row["email_verified_at"]:
                if mail.configured and resend_wait(conn, row["id"], "verify") == 0:
                    code = issue_code(conn, row["id"], "verify")
            else:
                start_session(conn, response, parent_id=row["id"])
                return parent_session_info(row)
        if code:
            send_code(email, row["first_name"], "verify", code)
        raise HTTPException(403, {
            "message": "Please confirm your email first. We've sent a code to " + email + ".",
            "code": "unverified",
            "email": email,
        })

    @app.post("/api/session/child")
    def child_log_in(body: ChildLogin, response: Response) -> dict[str, Any]:
        username = st.normalise_username(body.username)
        key = f"child:{username}"
        wait = limiter.wait_seconds(key)
        if wait:
            raise HTTPException(429, f"Too many wrong tries. Try again in {wait} seconds.")
        with db.session(settings.db_path) as conn:
            row = conn.execute("SELECT * FROM students WHERE username = ?", (username,)).fetchone()
            right = st.check_password(
                body.password, (row["password_hash"] if row else None) or st.DUMMY_HASH
            )
            if row is None or not right:
                limiter.failed(key)
                raise HTTPException(401, "That username or password isn't right. Ask a parent if you've forgotten it.")
            limiter.succeeded(key)
            start_session(conn, response, student_id=row["id"])
            return child_session_info(row)

    @app.post("/api/session/admin")
    def admin_log_in(body: ParentLogin, response: Response) -> dict[str, Any]:
        """The app owner's login. Owner accounts are made at the terminal (create-admin), not here."""
        email = st.normalise_email(body.email)
        key = f"admin:{email}"
        wait = limiter.wait_seconds(key)
        if wait:
            raise HTTPException(429, f"Too many wrong tries. Try again in {wait} seconds.")
        with db.session(settings.db_path) as conn:
            row = conn.execute("SELECT * FROM admins WHERE email = ?", (email,)).fetchone()
            right = st.check_password(body.password, row["password_hash"] if row else st.DUMMY_HASH)
            if row is None or not right:
                limiter.failed(key)
                raise HTTPException(401, "That email or password isn't right.")
            limiter.succeeded(key)
            start_session(conn, response, admin_id=row["id"])
            return admin_session_info(row)

    @app.delete("/api/session", status_code=204)
    def log_out(request: Request, response: Response) -> None:
        token = request.cookies.get(st.SESSION_COOKIE)
        if token:
            with db.session(settings.db_path) as conn:
                conn.execute("DELETE FROM sessions WHERE token_hash = ?", (st.token_hash(token),))
        response.delete_cookie(st.SESSION_COOKIE, path="/")

    @app.post("/api/password/forgot")
    def forgot_password(body: EmailOnly) -> dict[str, Any]:
        """For parents. A child who forgets their password asks a parent to set a new one."""
        require_mail()
        email = st.normalise_email(body.email)
        code = None
        with db.session(settings.db_path) as conn:
            row = parent_by_email(conn, email)
            if row is not None and row["email_verified_at"]:
                wait = resend_wait(conn, row["id"], "reset")
                if wait:
                    raise HTTPException(429, f"Please wait {wait} seconds before asking for another code.")
                code = issue_code(conn, row["id"], "reset")
        if code:
            send_code(email, row["first_name"], "reset", code)
        return {"ok": True}  # the same answer whether or not the email is registered

    @app.post("/api/password/reset")
    def reset_password(body: ResetIn) -> dict[str, Any]:
        email = st.normalise_email(body.email)
        problem = st.password_error(body.password, body.password_confirm, email)
        if problem:
            raise HTTPException(422, {
                "message": "Please fix the highlighted fields.", "fields": {problem[0]: problem[1]},
            })
        error: str | None = BAD_CODE
        with db.session(settings.db_path) as conn:
            row = parent_by_email(conn, email)
            if row is not None and row["email_verified_at"]:
                error = redeem_code(conn, row["id"], "reset", body.code)
                if error is None:
                    conn.execute(
                        "UPDATE parents SET password_hash = ? WHERE id = ?",
                        (st.hash_password(body.password), row["id"]),
                    )
                    conn.execute("DELETE FROM sessions WHERE parent_id = ?", (row["id"],))
                    limiter.succeeded(f"parent:{email}")
        if error:
            raise HTTPException(400, error)
        return {"ok": True}

    @app.get("/api/me")
    def me(request: Request) -> dict[str, Any]:
        role, row = current_principal(request)
        if role == "admin":
            return admin_session_info(row)
        return parent_session_info(row) if role == "parent" else child_session_info(row)

    # ---- API: practice (signed in) -----------------------------------------------------------

    @app.get("/api/chapters")
    def chapters(student: sqlite3.Row = Depends(current_child)) -> list[dict[str, Any]]:
        with db.session(settings.db_path) as conn:
            approved = approved_ids(conn)
        out = []
        for ch in bank().chapters.values():
            if ch.grade != student["grade"]:
                continue
            live = ch.live_questions(approved, student["board"])  # only questions for this student's board
            out.append({
                **ch.summary(approved),
                "practice_count": len(live),
                "by_difficulty": {d: sum(1 for q in live if q["difficulty"] == d) for d in DIFFICULTIES},
                # how many of each kind at each level: the practice page adds these up for the chosen topics
                "counts": {
                    d: {g: sum(1 for q in live if q["difficulty"] == d and question_group(q) == g) for g in QTYPE_GROUPS}
                    for d in DIFFICULTIES
                },
            })
        return [c for c in out if c["practice_count"] > 0]  # nothing to practise yet (e.g. all drafts): hidden

    @app.post("/api/rounds", status_code=201)
    def start_round(body: NewRound, student: sqlite3.Row = Depends(current_child)) -> dict[str, Any]:
        scope: dict[str, Any] | None = None
        with db.session(settings.db_path) as conn:
            approved = approved_ids(conn)
            if body.kind == "retry_wrong":
                if body.from_round_id is None:
                    raise HTTPException(422, "from_round_id is needed to retry wrong answers")
                parent = get_round(conn, body.from_round_id, student)
                results = round_results(conn, parent)
                qids = [i["id"] for i in results["items"] if not i["is_correct"]]
                chapter_key_ = parent["chapter_key"]
                scope = json.loads(parent["scope"]) if parent["scope"] else None
                kind = "retry_wrong"
                if not qids:
                    raise HTTPException(409, "Nothing to retry: every answer in that round was right")
            else:
                keys = list(dict.fromkeys(body.chapter_keys or ([body.chapter_key] if body.chapter_key else [])))
                if not keys:
                    raise HTTPException(422, "Pick at least one topic")
                picked = []
                for key in keys:
                    ch = bank().chapter(key)
                    if ch is None or ch.grade != student["grade"]:
                        raise HTTPException(404, "No such chapter")
                    picked.append(ch)
                if len({c.subject for c in picked}) > 1:
                    raise HTTPException(422, "Pick topics from one subject at a time")
                picked.sort(key=lambda c: c.chapter_no)
                pool = [q for c in picked for q in c.live_questions(approved, student["board"], body.qtype)]
                if body.difficulty != "any":
                    pool = [q for q in pool if q["difficulty"] == body.difficulty]
                if not pool:
                    kind_word = {"all": "", "objective": " objective", "short": " short answer", "long": " long answer"}[body.qtype]
                    level_word = "" if body.difficulty == "any" else f" {body.difficulty}"
                    raise HTTPException(409, f"These topics have no{level_word}{kind_word} questions yet. Try another level or type.")
                everything = body.count is None or body.count >= len(pool)
                if body.count is not None and body.count < len(pool):
                    # a random sample, so repeat rounds don't always start with the same questions
                    keep = sorted(random.sample(range(len(pool)), body.count))
                    pool = [pool[i] for i in keep]
                if body.difficulty == "any":
                    random.shuffle(pool)  # "Any" shows the questions in random order
                qids = [q["id"] for q in pool]
                chapter_key_ = picked[0].key
                single_full = len(picked) == 1 and body.difficulty == "any" and body.qtype == "all" and everything
                kind = "chapter" if single_full else "custom"
                if kind == "custom":
                    subject_name = SUBJECT_NAMES.get(picked[0].subject, picked[0].subject)
                    names = ", ".join(c.title for c in picked) if len(picked) <= 2 else f"{len(picked)} topics"
                    label = (f"{subject_name}: {names}" + ("" if body.difficulty == "any" else f" · {body.difficulty}")
                             + ("" if body.qtype == "all" else f" · {body.qtype} answer" if body.qtype != "objective" else " · objective"))
                    scope = {"subject": picked[0].subject, "chapters": [c.key for c in picked],
                             "difficulty": body.difficulty, "qtype": body.qtype, "count": body.count, "label": label}

            cur = conn.execute(
                "INSERT INTO rounds (chapter_key, kind, parent_round_id, question_ids, started_at,"
                " student_id, scope) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (chapter_key_, kind, body.from_round_id, json.dumps(qids), db.now(), student["id"],
                 json.dumps(scope) if scope else None),
            )
            round_id = cur.lastrowid
            ch = bank().chapter(chapter_key_)
            chapter_info = (
                {"key": "custom", "title": scope["label"], "subject": scope["subject"],
                 "chapters": scope["chapters"], "difficulty": scope["difficulty"], "qtype": scope.get("qtype", "all"),
                 "count": scope.get("count")}
                if scope else (ch.summary(approved) if ch else None)
            )
        return {
            "round_id": round_id,
            "kind": kind,
            "chapter": chapter_info,
            "questions": [public_question(bank().questions[q]) for q in qids],
        }

    @app.post("/api/rounds/{round_id}/answers")
    def answer(
        round_id: int, body: AnswerIn, student: sqlite3.Row = Depends(current_child)
    ) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            row = get_round(conn, round_id, student)
            if row["finished_at"]:
                raise HTTPException(409, "This round is already finished")
            if body.question_id not in json.loads(row["question_ids"]):
                raise HTTPException(404, "That question isn't in this round")
            q = bank().questions.get(body.question_id)
            if q is None:
                raise HTTPException(404, "That question is no longer in the question bank")
            try:
                is_correct = grade(q, body.chosen)
            except NotGradable as exc:
                raise HTTPException(422, str(exc)) from exc
            try:
                conn.execute(
                    "INSERT INTO answers (round_id, question_id, chosen, is_correct, answered_at)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (round_id, q["id"], body.chosen.strip().upper(), int(is_correct), db.now()),
                )
            except sqlite3.IntegrityError as exc:
                raise HTTPException(409, "That question was already answered in this round") from exc
            reward = rewards.on_answer(conn, student, q, is_correct=is_correct, round_id=round_id, written=False,
                                       today=today(), now=db.now())
        return {
            "is_correct": is_correct,
            "correct_answer": q["correct_answer"],
            "explanation": q["explanation"],
            "rewards": reward,
        }

    def written_question(conn: sqlite3.Connection, round_id: int, student: sqlite3.Row, qid: str) -> tuple[sqlite3.Row, dict[str, Any]]:
        row = get_round(conn, round_id, student)
        if row["finished_at"]:
            raise HTTPException(409, "This round is already finished")
        if qid not in json.loads(row["question_ids"]):
            raise HTTPException(404, "That question isn't in this round")
        q = bank().questions.get(qid)
        if q is None:
            raise HTTPException(404, "That question is no longer in the question bank")
        if q["type"] not in WRITTEN_TYPES:
            raise HTTPException(422, "That is a multiple-choice question: pick an option instead")
        return row, q

    def reveal_of(q: dict[str, Any]) -> dict[str, Any]:
        return {"model_answer": q["correct_answer"], "marking_rubric": q.get("marking_rubric") or [],
                "explanation": q["explanation"], "marks": q["marks"]}

    @app.post("/api/rounds/{round_id}/written")
    def written_answer(round_id: int, body: WrittenIn, student: sqlite3.Row = Depends(current_child)) -> dict[str, Any]:
        """A written answer is kept and marked at once by comparing it with the answer key (see grading.grade_written). The
        model answer and the marking points are shown with the marks. If the question has nothing the app can compare with,
        `auto` is false and the student marks it themself with /written/mark."""
        with db.session(settings.db_path) as conn:
            _, q = written_question(conn, round_id, student, body.question_id)
            existing = conn.execute("SELECT * FROM written_answers WHERE round_id = ? AND question_id = ?",
                                    (round_id, q["id"])).fetchone()
            if existing is not None and existing["awarded"] is not None:
                raise HTTPException(409, "That question was already answered in this round")
            if existing is None:
                conn.execute(
                    "INSERT INTO written_answers (round_id, question_id, answer_text, max_marks, submitted_at)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (round_id, q["id"], "(written on paper)" if body.on_paper else body.text.strip(), float(q["marks"]), db.now()))
            graded = None if body.on_paper else grade_written(q, body.text)
            if graded is None:
                return {**reveal_of(q), "auto": False}
            awarded = float(graded["awarded"])
            is_correct = awarded >= float(q["marks"]) / 2
            conn.execute("UPDATE written_answers SET awarded = ?, marked_at = ? WHERE round_id = ? AND question_id = ?",
                         (awarded, db.now(), round_id, q["id"]))
            conn.execute("INSERT INTO answers (round_id, question_id, chosen, is_correct, answered_at) VALUES (?, ?, ?, ?, ?)",
                         (round_id, q["id"], "W", int(is_correct), db.now()))
            reward = rewards.on_answer(conn, student, q, is_correct=is_correct, round_id=round_id, written=True,
                                       today=today(), now=db.now())
        return {**reveal_of(q), "auto": True, "is_correct": is_correct, "awarded": awarded, "rewards": reward,
                "confidence": graded["confidence"], "matched": graded["matched"], "missed": graded["missed"]}

    @app.post("/api/rounds/{round_id}/written/mark")
    def written_mark(round_id: int, body: WrittenMarkIn, student: sqlite3.Row = Depends(current_child)) -> dict[str, Any]:
        """Step 2: the student gives themself marks, in halves, up to what the question is worth. Half marks
        or more counts as right for progress."""
        with db.session(settings.db_path) as conn:
            _, q = written_question(conn, round_id, student, body.question_id)
            w = conn.execute("SELECT * FROM written_answers WHERE round_id = ? AND question_id = ?",
                             (round_id, q["id"])).fetchone()
            if w is None:
                raise HTTPException(409, "Write your answer first, then mark it")
            if w["awarded"] is not None:
                raise HTTPException(409, "That question was already marked")
            awarded = round(body.awarded * 2) / 2
            if awarded > w["max_marks"]:
                raise HTTPException(422, f"This question is worth {w['max_marks']:g} marks")
            is_correct = awarded >= w["max_marks"] / 2
            conn.execute("UPDATE written_answers SET awarded = ?, marked_at = ? WHERE round_id = ? AND question_id = ?",
                         (awarded, db.now(), round_id, q["id"]))
            conn.execute("INSERT INTO answers (round_id, question_id, chosen, is_correct, answered_at) VALUES (?, ?, ?, ?, ?)",
                         (round_id, q["id"], "W", int(is_correct), db.now()))
            reward = rewards.on_answer(conn, student, q, is_correct=is_correct, round_id=round_id, written=True,
                                       today=today(), now=db.now())
        return {"is_correct": is_correct, "awarded": awarded, "marks": w["max_marks"], "rewards": reward, **reveal_of(q)}

    @app.post("/api/rounds/{round_id}/finish")
    def finish(round_id: int, student: sqlite3.Row = Depends(current_child)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            row = get_round(conn, round_id, student)
            reward = None
            if not row["finished_at"]:
                conn.execute("UPDATE rounds SET finished_at = ? WHERE id = ?", (db.now(), round_id))
                row = get_round(conn, round_id, student)
                reward = rewards.on_finish(conn, student, round_id, today=today(), now=db.now(),
                                           chapters_live=reward_checks(student, approved_ids(conn)))
            return {**round_results(conn, row), "rewards": reward}

    @app.get("/api/rounds/{round_id}")
    def results(round_id: int, student: sqlite3.Row = Depends(current_child)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            r = round_results(conn, get_round(conn, round_id, student))
        if not r["finished_at"]:  # mid-round (a resumed page): don't hand over answers not yet given
            for item in r["items"]:
                if item["chosen"] is None:
                    item["correct_answer"] = None
                    item["explanation"] = None
        return r

    def reward_checks(student: sqlite3.Row, approved: Any) -> dict[str, Any]:
        """What the badges that need the question bank look at: subjects tried, and a topic fully right."""
        def subjects_answered(conn: sqlite3.Connection, sid: int) -> set[str]:
            rows = conn.execute("SELECT DISTINCT a.question_id FROM answers a JOIN rounds r ON r.id = a.round_id WHERE r.student_id = ?", (sid,))
            return {s for s in (question_subject(r["question_id"]) for r in rows) if s}

        def has_mastered_topic(conn: sqlite3.Connection, sid: int) -> bool:
            latest: dict[str, bool] = {}
            for a in conn.execute("SELECT a.question_id, a.is_correct FROM answers a JOIN rounds r ON r.id = a.round_id"
                                  " WHERE r.student_id = ? ORDER BY a.answered_at, a.rowid", (sid,)):
                latest[a["question_id"]] = bool(a["is_correct"])
            for ch in bank().chapters.values():
                if ch.grade != student["grade"]:
                    continue
                live = ch.live_questions(approved, student["board"])
                if len(live) >= rewards.MASTER_MIN_QUESTIONS and all(latest.get(q["id"]) for q in live):
                    return True
            return False

        return {"subjects_answered": subjects_answered, "has_mastered_topic": has_mastered_topic}

    def question_subject(qid: str) -> str | None:
        q = bank().questions.get(qid)
        return q["subject"] if q else None

    def build_progress(student: sqlite3.Row, subject: str | None = None) -> dict[str, Any]:
        """One student's progress. Used by the student's own page and by their parent's view.

        With a subject, everything (answers, days, rounds, chapters, mastery) is about that subject only.
        The `subjects` list is always for all subjects, so a page can offer the tabs."""
        sid = student["id"]
        with db.session(settings.db_path) as conn:
            rounds = conn.execute(
                "SELECT * FROM rounds WHERE student_id = ? AND finished_at IS NOT NULL"
                " ORDER BY finished_at, id",
                (sid,),
            ).fetchall()
            answers_all = conn.execute(
                "SELECT a.question_id, a.is_correct, a.answered_at FROM answers a"
                " JOIN rounds r ON r.id = a.round_id WHERE r.student_id = ?"
                " ORDER BY a.answered_at, a.rowid",
                (sid,),
            ).fetchall()
            approved = approved_ids(conn)
            finished = [(r, round_results(conn, r)) for r in rounds]
            # Marked practice-test questions from outside the bank (passages, writing, map work, diagrams, a parent's own),
            # filed under a chapter: the latest mark of each counts, as for bank questions.
            filed: dict[tuple[str, str, str], bool] = {}
            for m in conn.execute(
                "SELECT m.question_id, m.max_marks, m.awarded, m.chapter_key, m.topic, m.submission_id FROM submission_marks m"
                " JOIN test_submissions t ON t.id = m.submission_id JOIN paper_assignments a ON a.id = t.assignment_id"
                " WHERE a.student_id = ? AND t.status = 'marked' AND m.chapter_key IS NOT NULL AND m.topic IS NOT NULL"
                " ORDER BY t.marked_at, m.rowid", (sid,)):
                who = f"{m['submission_id']}:{m['question_id']}" if m["question_id"].startswith("own:") else m["question_id"]
                filed[(m["chapter_key"], m["topic"], who)] = m["awarded"] >= m["max_marks"] * 0.5
        extra_topics: dict[str, dict[str, list[bool]]] = defaultdict(lambda: defaultdict(list))
        for (ch_key, label, _), right in filed.items():
            extra_topics[ch_key][label].append(right)

        # Latest answer per question, across all of this student's rounds.
        latest_all = {a["question_id"]: bool(a["is_correct"]) for a in answers_all}
        scoped = [a for a in answers_all if subject is None or question_subject(a["question_id"]) == subject]
        latest = {a["question_id"]: bool(a["is_correct"]) for a in scoped}
        days = len({a["answered_at"][:10] for a in scoped})
        stamps = [a["answered_at"] for a in scoped]

        by_chapter: dict[str, list[dict[str, Any]]] = defaultdict(list)
        history: list[dict[str, Any]] = []
        for r, res in finished:
            scope = json.loads(r["scope"]) if r["scope"] else None
            home = bank().chapter(r["chapter_key"])
            round_subject = scope["subject"] if scope else (home.subject if home else None)
            if subject is not None and round_subject != subject:
                continue
            if scope:
                # A round over several chapters counts for each chapter by the questions it had from it.
                per: dict[str, list[int]] = defaultdict(lambda: [0, 0])
                for item in res["items"]:
                    q = bank().questions.get(item["id"])
                    if q is not None:
                        key = chapter_key(q["grade"], q["subject"], q["chapter_no"])
                        per[key][1] += 1
                        per[key][0] += 1 if item["is_correct"] else 0
                for key, (right, total) in per.items():
                    by_chapter[key].append({
                        "round_id": res["round_id"], "kind": r["kind"],
                        "percent": round(100 * right / total) if total else 0,
                    })
            else:
                by_chapter[r["chapter_key"]].append(res)
            history.append({
                "round_id": res["round_id"], "finished_at": res["finished_at"], "kind": res["kind"],
                "chapter_key": r["chapter_key"], "chapter_title": res["chapter"].get("title"),
                "subject": round_subject,
                "correct": res["correct"], "total": res["total"], "percent": res["percent"],
            })

        out = []
        for ch in bank().chapters.values():
            if subject is not None and ch.subject != subject:
                continue
            played = by_chapter.get(ch.key, [])
            live = ch.live_questions(approved)
            if (ch.grade != student["grade"] or not live) and not played:
                continue
            full = [r for r in played if r["kind"] in ("chapter", "custom")]
            topics: dict[str, list[bool]] = defaultdict(list)
            totals: dict[str, int] = defaultdict(int)
            for q in live:
                totals[q["sub_topic"]] += 1
                if q["id"] in latest:
                    topics[q["sub_topic"]].append(latest[q["id"]])
            for label, results in extra_topics.get(ch.key, {}).items():  # marked test questions from outside the bank
                topics[label].extend(results)
                totals[label] += len(results)
            weak = sorted(
                (
                    {"sub_topic": t, "right": sum(v), "seen": len(v)}
                    for t, v in topics.items()
                    if sum(v) / len(v) < WEAK_BELOW
                ),
                key=lambda w: (w["right"] / w["seen"], w["sub_topic"]),
            )
            out.append(
                {
                    **ch.summary(approved),
                    "rounds": len(played),
                    "best_percent": max((r["percent"] for r in full), default=None),
                    "latest_percent": full[-1]["percent"] if full else None,
                    "latest_round_id": played[-1]["round_id"] if played else None,
                    "mastered": sum(1 for q in live if latest.get(q["id"])),
                    "seen": sum(1 for q in live if q["id"] in latest),
                    "weak_sub_topics": weak,
                    # every sub-topic with how much of it has been seen, and how much of that was
                    # right the last time: what the mastery heat map is drawn from
                    "topics": [
                        {"sub_topic": t, "total": n, "seen": len(topics.get(t, [])),
                         "right": sum(topics.get(t, []))}
                        for t, n in sorted(totals.items())
                    ],
                }
            )

        subjects = []
        for subj in dict.fromkeys(c.subject for c in bank().chapters.values() if c.grade == student["grade"]):
            live = [q for c in bank().chapters.values() if c.subject == subj and c.grade == student["grade"]
                    for q in c.live_questions(approved)]
            if not live:
                continue
            subjects.append({
                "subject": subj,
                "subject_name": SUBJECT_NAMES.get(subj, subj),
                "topics": len({q["chapter_no"] for q in live}),
                "practice_count": len(live),
                "seen": sum(1 for q in live if q["id"] in latest_all),
                "mastered": sum(1 for q in live if latest_all.get(q["id"])),
                "answers": sum(1 for a in answers_all if question_subject(a["question_id"]) == subj),
            })
        return {
            "subject": subject,
            "subjects": subjects,
            "days_practised": days, "answers": len(scoped), "chapters": out,
            "history": history[-60:],  # finished rounds, oldest first: the score-over-time chart
            "activity": daily_activity(stamps, 28),
        }

    def subject_filter(subject: str | None) -> str | None:
        if subject is not None and subject not in SUBJECT_NAMES:
            raise HTTPException(422, "No such subject")
        return subject

    @app.get("/api/progress")
    def progress(subject: str | None = None, student: sqlite3.Row = Depends(current_child)) -> dict[str, Any]:
        return build_progress(student, subject_filter(subject))

    # ---- API: marks and reports on questions (students) ---------------------------------------

    def marks_of(conn: sqlite3.Connection, student_id: int, qid: str) -> list[str]:
        return [
            r["mark"] for r in conn.execute(
                "SELECT mark FROM question_marks WHERE student_id = ? AND question_id = ? ORDER BY mark",
                (student_id, qid),
            )
        ]

    def markable_question(conn: sqlite3.Connection, student: sqlite3.Row, qid: str) -> dict[str, Any]:
        """A question this student could be shown: right grade, practice type, approved if it was a draft."""
        q = bank().questions.get(qid)
        if (
            q is None or q["grade"] != student["grade"] or q["type"] not in PRACTICE_TYPES
            or (is_draft(q) and qid not in approved_ids(conn))
        ):
            raise HTTPException(404, "No such question")
        return q

    def known_mark(mark: str) -> str:
        if mark not in MARKS:
            raise HTTPException(404, "No such mark")
        return mark

    # -- a report about a question: what the owner is told, and what the student is told --

    KIND_WORDS = {"incorrect": "looks incorrect", "out_of_syllabus": "is out of the syllabus"}

    def report_context(
        conn: sqlite3.Connection, student: sqlite3.Row, q: dict[str, Any], round_id: int | None
    ) -> dict[str, Any]:
        """Everything the owner needs to judge a report, written down when it was made."""
        who = st.public_child(student)
        ch = bank().chapter(chapter_key(q["grade"], q["subject"], q["chapter_no"]))
        ctx: dict[str, Any] = {
            "student": {k: who[k] for k in ("first_name", "last_name", "grade", "section", "school", "board", "board_name")},
            "question": {
                "id": q["id"], "subject": q["subject"], "subject_name": SUBJECT_NAMES.get(q["subject"], q["subject"]),
                "chapter_no": q["chapter_no"], "chapter_title": ch.title if ch else q.get("chapter_title"),
                "sub_topic": q["sub_topic"], "difficulty": q["difficulty"], "type": q["type"],
            },
            "practice": None,
            "exams": [],
        }
        row = None
        if round_id is not None:
            row = conn.execute("SELECT * FROM rounds WHERE id = ? AND student_id = ?", (round_id, student["id"])).fetchone()
            if row is not None and q["id"] not in json.loads(row["question_ids"]):
                row = None
        if row is not None:
            scope = json.loads(row["scope"]) if row["scope"] else None
            home = bank().chapter(row["chapter_key"])
            topics = [c.title for k in (scope["chapters"] if scope else [row["chapter_key"]]) if (c := bank().chapter(k))]
            ans = conn.execute("SELECT chosen, is_correct FROM answers WHERE round_id = ? AND question_id = ?", (round_id, q["id"])).fetchone()
            ctx["practice"] = {
                "round_id": round_id,
                "kind": {"chapter": "A whole chapter", "custom": "Chosen topics", "retry_wrong": "Retry of wrong answers"}[row["kind"]],
                "difficulty_selected": scope["difficulty"] if scope else "any",
                "count_selected": scope.get("count") if scope else None,
                "topics_selected": topics or ([home.title] if home else []),
                "answer_given": ans["chosen"] if ans else None,
                "answer_was_right": bool(ans["is_correct"]) if ans else None,
            }
        key = chapter_key(q["grade"], q["subject"], q["chapter_no"])
        for ev in reminders.events_for_student(conn, student):
            if ev["kind"] != "exam" or ev["end_date"] < today().isoformat():
                continue
            keys = json.loads(ev["chapter_keys"]) if ev["chapter_keys"] else []
            if (key in keys) or (not keys and ev["subject"] == q["subject"]):
                ctx["exams"].append({
                    "title": ev["title"], "start_date": ev["start_date"],
                    "syllabus": (ev["syllabus_text"] or "")[:600] or None,
                })
        return ctx

    def make_notice(
        conn: sqlite3.Connection, recipient: str, kind: str, report_id: int, title: str, body: str,
        student_id: int | None = None,
    ) -> int:
        cur = conn.execute(
            "INSERT INTO notices (recipient, student_id, kind, report_id, title, body, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (recipient, student_id, kind, report_id, title, body, db.now()))
        return int(cur.lastrowid)

    def notify_parent(
        conn: sqlite3.Connection, parent_id: int, kind: str, title: str, body: str, claim_id: int | None = None,
        assignment_id: int | None = None, link: str = "/parent/rewards/", link_label: str = "Open Rewards",
    ) -> None:
        """A message for a parent in their bell, and by email when they have email reminders on and mail is set up.
        A failing mailbox never blocks what the child did."""
        conn.execute(
            "INSERT INTO notices (recipient, parent_id, kind, claim_id, assignment_id, title, body, created_at)"
            " VALUES ('parent', ?, ?, ?, ?, ?, ?, ?)", (parent_id, kind, claim_id, assignment_id, title, body, db.now()))
        p = conn.execute("SELECT email, notify_email FROM parents WHERE id = ?", (parent_id,)).fetchone()
        if p is not None and p["notify_email"] and mail.configured:
            try:
                mail.send(p["email"], title, f"{body}\n\n{link_label}: {settings.public_url}{link}\n\n— OwlMate")
            except MailError:
                logging.getLogger("owlmate").warning("couldn't email a parent about a treat request")

    app.state.notify_parent = notify_parent

    def context_lines(ctx: dict[str, Any], text: str) -> list[str]:
        s, q, p = ctx["student"], ctx["question"], ctx["practice"]
        lines = [
            f"Student: {s['first_name']} {s['last_name']}, Grade {s['grade']}{('-' + s['section']) if s['section'] else ''}, "
            f"{s['school']}, {s['board_name']}",
            f"Question: {q['subject_name']}, chapter {q['chapter_no']} ({q['chapter_title']}), {q['sub_topic']}, {q['difficulty']}",
        ]
        if p:
            lines.append(f"Practice they chose: {p['kind']}; topics: {', '.join(p['topics_selected'])}; difficulty: {p['difficulty_selected']}"
                         + (f"; their answer: {p['answer_given']}" if p["answer_given"] else ""))
        for e in ctx["exams"]:
            lines.append(f"Exam syllabus: {e['title']} on {e['start_date']}" + (f" ({e['syllabus']})" if e["syllabus"] else ""))
        lines.append(f"What they said: {text}" if text else "They added no words.")
        return lines

    def email_owner_about_reports() -> None:
        """Email the owner about new reports. At most 5 emails an hour: the rest wait and are counted in the next one."""
        try:
            with db.session(settings.db_path) as conn:
                hour_ago = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(timespec="seconds")
                if conn.execute("SELECT COUNT(DISTINCT emailed_at) FROM notices WHERE recipient = 'admin' AND emailed_at >= ?", (hour_ago,)).fetchone()[0] >= 5:
                    return
                waiting = conn.execute(
                    "SELECT n.*, f.text, f.kind AS fkind, f.context FROM notices n JOIN question_feedback f ON f.id = n.report_id"
                    " WHERE n.recipient = 'admin' AND n.kind = 'report_received' AND n.emailed_at IS NULL ORDER BY n.id").fetchall()
                admins = [r["email"] for r in conn.execute("SELECT email FROM admins")]
                if not waiting or not admins or not mail.configured:
                    return
                latest = waiting[-1]
                body = "\n".join(context_lines(json.loads(latest["context"]), latest["text"]))
                if len(waiting) > 1:
                    body += f"\n\n{len(waiting) - 1} earlier report(s) are waiting too."
                body += f"\n\nLook at it and accept or reject it: {settings.public_url}/admin/reports/\n\n— OwlMate"
                for to in admins:
                    mail.send(to, latest["title"], body)
                stamp = datetime.now(timezone.utc).isoformat(timespec="microseconds")  # one per email, so they can be counted
                conn.execute(f"UPDATE notices SET emailed_at = ? WHERE id IN ({','.join('?' * len(waiting))})", [stamp, *[w['id'] for w in waiting]])
        except Exception:  # noqa: BLE001  (a mail problem must never get in the way of a student's report)
            pass

    def file_report(
        conn: sqlite3.Connection, student: sqlite3.Row, q: dict[str, Any], kind: str, text: str, round_id: int | None
    ) -> int:
        """Record a report with its context, and tell the owner and the student."""
        ctx = report_context(conn, student, q, round_id)
        cur = conn.execute(
            "INSERT INTO question_feedback (student_id, question_id, content_hash, kind, text, created_at, context)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (student["id"], q["id"], bank().hashes[q["id"]], kind, text, db.now(), json.dumps(ctx)))
        rid = int(cur.lastrowid)
        who = f"{student['first_name']} (Grade {student['grade']}, {student['school']})"
        make_notice(conn, "admin", "report_received", rid,
                    f"{who} says a {ctx['question']['subject_name']} question {KIND_WORDS[kind]}",
                    "\n".join(context_lines(ctx, text)))
        make_notice(conn, "child", "report_sent", rid, "Your report was sent",
                    f"Thank you. The app owner will look at your report about “{q['stem'][:80]}” and tell you what they decide.",
                    student_id=student["id"])
        return rid

    @app.put("/api/questions/{question_id}/marks/{mark}")
    def set_mark(
        question_id: str, mark: str, round_id: int | None = None, student: sqlite3.Row = Depends(current_child)
    ) -> dict[str, Any]:
        known_mark(mark)
        if mark == "incorrect":
            raise HTTPException(422, "To say a question is wrong, send a report that says what is wrong")
        with db.session(settings.db_path) as conn:
            q = markable_question(conn, student, question_id)
            conn.execute(
                "INSERT OR IGNORE INTO question_marks (student_id, question_id, mark, created_at)"
                " VALUES (?, ?, ?, ?)",
                (student["id"], question_id, mark, db.now()),
            )
            filed = False
            if mark == "out_of_syllabus" and conn.execute(
                "SELECT 1 FROM question_feedback WHERE student_id = ? AND question_id = ?"
                " AND kind = 'out_of_syllabus' AND status = 'open'",
                (student["id"], question_id),
            ).fetchone() is None:
                file_report(conn, student, q, "out_of_syllabus", "", round_id)
                filed = True
            marks = marks_of(conn, student["id"], question_id)
        if filed:
            email_owner_about_reports()
        return {"marks": marks}

    @app.delete("/api/questions/{question_id}/marks/{mark}")
    def clear_mark(
        question_id: str, mark: str, student: sqlite3.Row = Depends(current_child)
    ) -> dict[str, Any]:
        known_mark(mark)
        with db.session(settings.db_path) as conn:
            markable_question(conn, student, question_id)
            conn.execute(
                "DELETE FROM question_marks WHERE student_id = ? AND question_id = ? AND mark = ?",
                (student["id"], question_id, mark),
            )
            if mark == "out_of_syllabus":  # they changed their mind before the owner looked
                conn.execute(
                    "DELETE FROM question_feedback WHERE student_id = ? AND question_id = ?"
                    " AND kind = 'out_of_syllabus' AND status = 'open'",
                    (student["id"], question_id),
                )
            # An "incorrect" report that was already sent stays on record for the owner.
            return {"marks": marks_of(conn, student["id"], question_id)}

    @app.post("/api/questions/{question_id}/report", status_code=201)
    def report_question(
        question_id: str, body: ReportIn, student: sqlite3.Row = Depends(current_child)
    ) -> dict[str, Any]:
        text = body.text.strip()
        if len(text) < 5:
            raise HTTPException(422, "Please say what is wrong, in a few words at least.")
        with db.session(settings.db_path) as conn:
            q = markable_question(conn, student, question_id)
            open_reports = conn.execute(
                "SELECT COUNT(*) FROM question_feedback WHERE student_id = ? AND question_id = ?"
                " AND kind = 'incorrect' AND status = 'open'",
                (student["id"], question_id),
            ).fetchone()[0]
            if open_reports >= 3:
                raise HTTPException(409, "You have already sent a few reports about this question. Thank you!")
            conn.execute(
                "INSERT OR IGNORE INTO question_marks (student_id, question_id, mark, created_at)"
                " VALUES (?, ?, 'incorrect', ?)",
                (student["id"], question_id, db.now()),
            )
            file_report(conn, student, q, "incorrect", text, body.round_id)
            marks = marks_of(conn, student["id"], question_id)
        email_owner_about_reports()
        return {"marks": marks}

    # ---- API: a pasted list of topics ----------------------------------------------------------

    @app.post("/api/topics/match")
    def topics_match(body: TopicsMatchIn, student: sqlite3.Row = Depends(current_child)) -> dict[str, Any]:
        """Which of one subject's chapters a pasted or uploaded list of topics is about. It only
        suggests: the student sees the result and chooses. No AI, and nothing is saved."""
        if body.subject not in SUBJECT_NAMES:
            raise HTTPException(422, "No such subject")
        if not body.text.strip():
            raise HTTPException(422, "Paste or upload the topics first")
        with db.session(settings.db_path) as conn:
            approved = approved_ids(conn)
        chapters = []
        for ch in bank().chapters.values():
            if ch.grade == student["grade"] and ch.subject == body.subject:
                live = ch.live_questions(approved)
                if live:
                    chapters.append({
                        "key": ch.key, "chapter_no": ch.chapter_no, "title": ch.title,
                        "sub_topics": sorted({q["sub_topic"] for q in live}),
                    })
        return match_topics(body.text, chapters)

    # ---- API: parent area --------------------------------------------------------------------
    # Everything here needs a parent session. A child's session gets "403 This page is for parents".

    def child_of(conn: sqlite3.Connection, parent: sqlite3.Row, child_id: int) -> sqlite3.Row:
        row = conn.execute(
            "SELECT * FROM students WHERE id = ? AND parent_id = ?", (child_id, parent["id"])
        ).fetchone()
        if row is None:  # also when it's another family's child: don't reveal it exists
            raise HTTPException(404, "No such child")
        return row

    def child_summary(conn: sqlite3.Connection, child: sqlite3.Row) -> dict[str, Any]:
        mine = "FROM answers a JOIN rounds r ON r.id = a.round_id WHERE r.student_id = ?"
        answers, days, last = conn.execute(
            f"SELECT COUNT(*), COUNT(DISTINCT substr(a.answered_at, 1, 10)), MAX(a.answered_at) {mine}",
            (child["id"],),
        ).fetchone()
        latest = conn.execute(
            "SELECT * FROM rounds WHERE student_id = ? AND finished_at IS NOT NULL"
            " ORDER BY finished_at DESC, id DESC LIMIT 1",
            (child["id"],),
        ).fetchone()
        last_round = None
        if latest is not None:
            r = round_results(conn, latest)
            last_round = {
                "round_id": r["round_id"], "chapter_title": r["chapter"].get("title"),
                "percent": r["percent"], "finished_at": r["finished_at"],
            }
        return {
            **st.public_child(child), "answers": answers, "days_practised": days,
            "last_practised": last, "latest_round": last_round,
        }

    @app.get("/api/parent/children")
    def list_children(parent: sqlite3.Row = Depends(current_parent)) -> list[dict[str, Any]]:
        with db.session(settings.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM students WHERE parent_id = ? ORDER BY first_name, id", (parent["id"],)
            ).fetchall()
            return [child_summary(conn, c) for c in rows]

    @app.post("/api/parent/children", status_code=201)
    def add_child(body: dict[str, Any], parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        values, errors = st.validate_child(body, creating=True)
        if errors:
            raise HTTPException(422, {"message": "Please fix the highlighted fields.", "fields": errors})
        taken = HTTPException(409, {
            "message": "That username is taken.",
            "fields": {"username": "That username is taken. Please choose another."},
        })
        with db.session(settings.db_path) as conn:
            first_child = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0
            try:
                cur = conn.execute(
                    "INSERT INTO students (parent_id, username, password_hash, first_name, last_name,"
                    " school, board, grade, section, date_of_birth, created_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        parent["id"], values["username"], st.hash_password(values["password"]),
                        values["first_name"], values["last_name"], values["school"], values["board"],
                        values["grade"], values["section"], values["date_of_birth"], db.now(),
                    ),
                )
            except sqlite3.IntegrityError:
                raise taken from None
            if first_child:  # rounds played before accounts existed belong to the first child
                conn.execute("UPDATE rounds SET student_id = ? WHERE student_id IS NULL", (cur.lastrowid,))
            return child_summary(conn, child_of(conn, parent, cur.lastrowid))

    @app.patch("/api/parent/children/{child_id}")
    def edit_child(
        child_id: int, body: dict[str, Any], parent: sqlite3.Row = Depends(current_parent)
    ) -> dict[str, Any]:
        values, errors = st.validate_child(body, creating=False)
        if errors:
            raise HTTPException(422, {"message": "Please fix the highlighted fields.", "fields": errors})
        with db.session(settings.db_path) as conn:
            child_of(conn, parent, child_id)
            conn.execute(
                "UPDATE students SET first_name = ?, last_name = ?, school = ?, board = ?, grade = ?,"
                " section = ?, date_of_birth = ? WHERE id = ?",
                (
                    values["first_name"], values["last_name"], values["school"], values["board"],
                    values["grade"], values["section"], values["date_of_birth"], child_id,
                ),
            )
            return child_summary(conn, child_of(conn, parent, child_id))

    @app.post("/api/parent/children/{child_id}/login")
    def set_child_login(
        child_id: int, body: ChildLoginIn, parent: sqlite3.Row = Depends(current_parent)
    ) -> dict[str, Any]:
        """Set a child's username and password (new child, reset, or a profile that has none yet).
        The parent types their own password too, so someone at a parent's left-open screen can't
        change a child's login."""
        key = f"parent:{parent['email']}"
        wait = limiter.wait_seconds(key)
        if wait:
            raise HTTPException(429, f"Too many wrong tries. Try again in {wait} seconds.")
        if not st.check_password(body.parent_password, parent["password_hash"]):
            limiter.failed(key)
            raise HTTPException(422, {
                "message": "Your own password isn't right.",
                "fields": {"parent_password": "That isn't your password."},
            })
        username = st.normalise_username(body.username)
        errors: dict[str, str] = {}
        if msg := st.username_error(username):
            errors["username"] = msg
        elif problem := st.password_error(
            body.password, body.password_confirm, username, st.MIN_CHILD_PASSWORD
        ):
            errors[problem[0]] = problem[1]
        if errors:
            raise HTTPException(422, {"message": "Please fix the highlighted fields.", "fields": errors})
        with db.session(settings.db_path) as conn:
            child_of(conn, parent, child_id)
            limiter.succeeded(key)
            try:
                conn.execute(
                    "UPDATE students SET username = ?, password_hash = ? WHERE id = ?",
                    (username, st.hash_password(body.password), child_id),
                )
            except sqlite3.IntegrityError:
                raise HTTPException(409, {
                    "message": "That username is taken.",
                    "fields": {"username": "That username is taken. Please choose another."},
                }) from None
            conn.execute("DELETE FROM sessions WHERE student_id = ?", (child_id,))
            return child_summary(conn, child_of(conn, parent, child_id))

    @app.get("/api/parent/children/{child_id}/progress")
    def child_progress(
        child_id: int, subject: str | None = None, parent: sqlite3.Row = Depends(current_parent)
    ) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            child = child_of(conn, parent, child_id)
        return {"child": st.public_child(child), **build_progress(child, subject_filter(subject))}

    @app.get("/api/parent/children/{child_id}/rounds/{round_id}")
    def child_round(
        child_id: int, round_id: int, parent: sqlite3.Row = Depends(current_parent)
    ) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            child = child_of(conn, parent, child_id)
            return {"child": st.public_child(child), **round_results(conn, get_round(conn, round_id, child))}

    @app.post("/api/parent/children/{child_id}/delete")
    def delete_child(
        child_id: int, body: DeleteChildIn, parent: sqlite3.Row = Depends(current_parent)
    ) -> dict[str, Any]:
        """Remove a child and everything they did. Asks for the parent's own password and the
        child's first name, and saves a full backup first so a mistake can be undone."""
        key = f"parent:{parent['email']}"
        wait = limiter.wait_seconds(key)
        if wait:
            raise HTTPException(429, f"Too many wrong tries. Try again in {wait} seconds.")
        if not st.check_password(body.parent_password, parent["password_hash"]):
            limiter.failed(key)
            raise HTTPException(422, {
                "message": "Your own password isn't right.",
                "fields": {"parent_password": "That isn't your password."},
            })
        with db.session(settings.db_path) as conn:
            child = child_of(conn, parent, child_id)
        if st.clean(body.confirm_name).lower() != child["first_name"].lower():
            raise HTTPException(422, {
                "message": "Please type their first name exactly.",
                "fields": {"confirm_name": f"Type {child['first_name']} to confirm."},
            })
        limiter.succeeded(key)
        backup = db.backup(settings.db_path, settings.backup_dir)  # before anything is deleted
        with db.session(settings.db_path) as conn:
            conn.execute(
                "DELETE FROM answers WHERE round_id IN (SELECT id FROM rounds WHERE student_id = ?)",
                (child_id,),
            )
            conn.execute("DELETE FROM rounds WHERE student_id = ?", (child_id,))
            conn.execute("DELETE FROM sessions WHERE student_id = ?", (child_id,))
            conn.execute("DELETE FROM students WHERE id = ? AND parent_id = ?", (child_id, parent["id"]))
        return {"ok": True, "backup": backup.name}

    @app.post("/api/parent/email/change")
    def start_email_change(body: EmailChangeIn, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        """Step 1: send a code to the NEW address. The old email keeps working until it is typed."""
        require_mail()
        key = f"parent:{parent['email']}"
        wait = limiter.wait_seconds(key)
        if wait:
            raise HTTPException(429, f"Too many wrong tries. Try again in {wait} seconds.")
        if not st.check_password(body.password, parent["password_hash"]):
            limiter.failed(key)
            raise HTTPException(422, {
                "message": "Your own password isn't right.",
                "fields": {"password": "That isn't your password."},
            })
        limiter.succeeded(key)
        new = st.normalise_email(body.email)
        if problem := st.email_error(new, "New email"):
            raise HTTPException(422, {"message": problem, "fields": {"email": problem}})
        if new == parent["email"]:
            raise HTTPException(422, {
                "message": "That is already your email.", "fields": {"email": "That is already your email."},
            })
        with db.session(settings.db_path) as conn:
            other = parent_by_email(conn, new)
            if other is not None and other["id"] != parent["id"]:
                if other["email_verified_at"]:
                    raise HTTPException(409, {
                        "message": "That email is already registered.",
                        "fields": {"email": "That email is already registered to another account."},
                    })
                conn.execute("DELETE FROM parents WHERE id = ?", (other["id"],))  # a never-confirmed sign-up
            if parent["pending_email"] == new:
                wait = resend_wait(conn, parent["id"], "change_email")
                if wait:
                    raise HTTPException(429, f"Please wait {wait} seconds before asking for another code.")
            conn.execute("UPDATE parents SET pending_email = ? WHERE id = ?", (new, parent["id"]))
            code = issue_code(conn, parent["id"], "change_email")
            row = conn.execute("SELECT * FROM parents WHERE id = ?", (parent["id"],)).fetchone()
        send_code(new, parent["first_name"], "change_email", code)
        return parent_session_info(row)

    @app.post("/api/parent/email/confirm")
    def confirm_email_change(
        body: CodeIn, request: Request, parent: sqlite3.Row = Depends(current_parent)
    ) -> dict[str, Any]:
        """Step 2: type the code that was sent to the new address."""
        error: str | None = "There's no email change waiting. Start again."
        old_email, updated = parent["email"], None
        with db.session(settings.db_path) as conn:
            row = conn.execute("SELECT * FROM parents WHERE id = ?", (parent["id"],)).fetchone()
            if row["pending_email"]:
                error = redeem_code(conn, parent["id"], "change_email", body.code)
                if error is None:
                    clash = parent_by_email(conn, row["pending_email"])
                    if clash is not None and clash["id"] != parent["id"]:
                        error = "That email was taken in the meantime. Please choose another."
                        conn.execute("UPDATE parents SET pending_email = NULL WHERE id = ?", (parent["id"],))
                    else:
                        conn.execute(
                            "UPDATE parents SET email = pending_email, pending_email = NULL WHERE id = ?",
                            (parent["id"],),
                        )
                        keep = st.token_hash(request.cookies.get(st.SESSION_COOKIE, ""))
                        conn.execute(  # every other device has to log in again with the new email
                            "DELETE FROM sessions WHERE parent_id = ? AND token_hash != ?",
                            (parent["id"], keep),
                        )
                        limiter.succeeded(f"parent:{old_email}")
                        updated = conn.execute("SELECT * FROM parents WHERE id = ?", (parent["id"],)).fetchone()
        if error:
            raise HTTPException(400, error)
        try:  # tell the old address, in case this wasn't the owner; failing to send isn't fatal
            subject, text = st.email_changed_notice(updated["first_name"], updated["email"])
            mail.send(old_email, subject, text)
        except MailError:
            pass
        return parent_session_info(updated)

    # ---- API: academic calendar (part of the Study plan), reminders and alerts ------------------

    def signing_key() -> bytes:
        if "k" not in keys:
            keys["k"] = reminders.load_secret(settings.secret_path)
        return keys["k"]

    def today() -> date:
        return app.state.today()

    def field_error(field: str, message: str) -> HTTPException:
        return HTTPException(422, {"message": message, "fields": {field: message}})

    def event_view(conn: sqlite3.Connection, e: sqlite3.Row, *, reminders_too: bool) -> dict[str, Any]:
        chapter_keys = json.loads(e["chapter_keys"]) if e["chapter_keys"] else []
        chapters = []
        for k in chapter_keys:
            ch = bank().chapter(k)
            if ch is not None:
                chapters.append({"key": k, "chapter_no": ch.chapter_no, "title": ch.title})
        who = None
        if e["student_id"] is not None:
            row = conn.execute("SELECT first_name FROM students WHERE id = ?", (e["student_id"],)).fetchone()
            who = row["first_name"] if row else None
        out = {
            "id": e["id"], "kind": e["kind"], "kind_name": academic.KIND_NAMES[e["kind"]], "title": e["title"],
            "start_date": e["start_date"], "end_date": e["end_date"], "student_id": e["student_id"],
            "child_name": who, "subject": e["subject"],
            "subject_name": SUBJECT_NAMES.get(e["subject"]) if e["subject"] else None,
            "chapters": chapters, "notes": e["notes"],
            "syllabus_text": e["syllabus_text"],
            "syllabus_unmatched": json.loads(e["syllabus_unmatched"]) if e["syllabus_unmatched"] else [],
        }
        if reminders_too and e["kind"] == "exam":
            out["reminders"] = reminders.mute_state(conn, e["id"], today())
        return out

    def checked_event(conn: sqlite3.Connection, parent: sqlite3.Row, body: EventIn) -> dict[str, Any]:
        try:
            values = academic.clean_event(body.model_dump())
        except academic.EventError as exc:
            raise field_error(exc.field, exc.message) from None
        if body.student_id is not None:
            if conn.execute("SELECT 1 FROM students WHERE id = ? AND parent_id = ?", (body.student_id, parent["id"])).fetchone() is None:
                raise field_error("student_id", "Choose one of your children, or all of them.")
        values["student_id"] = body.student_id
        chapter_keys = None
        if values["kind"] == "exam" and body.chapter_keys:
            for key in body.chapter_keys:
                ch = bank().chapter(key)
                if ch is None:
                    raise field_error("chapter_keys", "One of those chapters doesn't exist.")
                if values["subject"] is not None and ch.subject != values["subject"]:
                    raise field_error("chapter_keys", "Those chapters aren't all in the chosen subject.")
            chapter_keys = json.dumps(list(dict.fromkeys(body.chapter_keys)))
        values["chapter_keys"] = chapter_keys
        syllabus = (body.syllabus_text or "").strip() if values["kind"] == "exam" else ""
        values["syllabus_text"] = syllabus or None
        unmatched = [" ".join(x.split())[:200] for x in (body.syllabus_unmatched or []) if x.strip()] if syllabus else []
        values["syllabus_unmatched"] = json.dumps(unmatched) if unmatched else None
        return values

    def own_event(conn: sqlite3.Connection, parent: sqlite3.Row, event_id: int) -> sqlite3.Row:
        row = conn.execute(
            "SELECT * FROM calendar_events WHERE id = ? AND parent_id = ?", (event_id, parent["id"])
        ).fetchone()
        if row is None:
            raise HTTPException(404, "No such calendar entry")
        return row

    def insert_event(conn: sqlite3.Connection, parent: sqlite3.Row, values: dict[str, Any]) -> int:
        count = conn.execute("SELECT COUNT(*) FROM calendar_events WHERE parent_id = ?", (parent["id"],)).fetchone()[0]
        if count >= academic.MAX_EVENTS_PER_PARENT:
            raise HTTPException(409, f"The calendar is full ({academic.MAX_EVENTS_PER_PARENT} entries).")
        stamp = db.now()
        cur = conn.execute(
            "INSERT INTO calendar_events (parent_id, student_id, kind, title, start_date, end_date, subject,"
            " chapter_keys, notes, syllabus_text, syllabus_unmatched, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (parent["id"], values["student_id"], values["kind"], values["title"], values["start_date"],
             values["end_date"], values["subject"], values["chapter_keys"], values["notes"],
             values.get("syllabus_text"), values.get("syllabus_unmatched"), stamp, stamp),
        )
        return int(cur.lastrowid)

    @app.get("/api/parent/calendar")
    def parent_calendar(
        student_id: int | None = None, parent: sqlite3.Row = Depends(current_parent)
    ) -> list[dict[str, Any]]:
        with db.session(settings.db_path) as conn:
            if student_id is not None:
                child_of(conn, parent, student_id)
                rows = conn.execute(
                    "SELECT * FROM calendar_events WHERE parent_id = ? AND (student_id = ? OR student_id IS NULL)"
                    " ORDER BY start_date, id", (parent["id"], student_id)).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM calendar_events WHERE parent_id = ? ORDER BY start_date, id", (parent["id"],)).fetchall()
            return [event_view(conn, r, reminders_too=True) for r in rows]

    @app.get("/api/parent/topics")
    def parent_topics(parent: sqlite3.Row = Depends(current_parent)) -> list[dict[str, Any]]:
        """Chapters of the grades this parent's children are in, for choosing what an exam covers."""
        with db.session(settings.db_path) as conn:
            grades = {r["grade"] for r in conn.execute("SELECT grade FROM students WHERE parent_id = ?", (parent["id"],))}
        return [
            {"key": c.key, "grade": c.grade, "subject": c.subject, "subject_name": SUBJECT_NAMES.get(c.subject, c.subject),
             "chapter_no": c.chapter_no, "title": c.title}
            for c in bank().chapters.values() if c.grade in grades
        ]

    @app.post("/api/parent/calendar/events", status_code=201)
    def add_event(body: EventIn, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            values = checked_event(conn, parent, body)
            event_id = insert_event(conn, parent, values)
            return event_view(conn, own_event(conn, parent, event_id), reminders_too=True)

    @app.patch("/api/parent/calendar/events/{event_id}")
    def change_event(event_id: int, body: EventIn, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            own_event(conn, parent, event_id)
            v = checked_event(conn, parent, body)
            conn.execute(
                "UPDATE calendar_events SET student_id = ?, kind = ?, title = ?, start_date = ?, end_date = ?,"
                " subject = ?, chapter_keys = ?, notes = ?, syllabus_text = ?, syllabus_unmatched = ?,"
                " updated_at = ? WHERE id = ?",
                (v["student_id"], v["kind"], v["title"], v["start_date"], v["end_date"], v["subject"],
                 v["chapter_keys"], v["notes"], v["syllabus_text"], v["syllabus_unmatched"], db.now(), event_id),
            )
            return event_view(conn, own_event(conn, parent, event_id), reminders_too=True)

    @app.delete("/api/parent/calendar/events/{event_id}")
    def delete_event(event_id: int, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            own_event(conn, parent, event_id)
            conn.execute("DELETE FROM calendar_events WHERE id = ?", (event_id,))
        return {"ok": True}

    @app.post("/api/parent/calendar/import")
    def import_calendar(body: ImportIn, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        """Read a calendar from CSV text. With dry_run it only says what it found; otherwise it adds the
        entries that are valid and not already there."""
        events, problems = academic.parse_csv(body.text)
        with db.session(settings.db_path) as conn:
            if body.student_id is not None:
                child_of(conn, parent, body.student_id)
            fresh, duplicates = [], 0
            for ev in events:
                same = conn.execute(
                    "SELECT 1 FROM calendar_events WHERE parent_id = ? AND student_id IS ? AND kind = ? AND title = ?"
                    " AND start_date = ? AND end_date = ?",
                    (parent["id"], body.student_id, ev["kind"], ev["title"], ev["start_date"], ev["end_date"]),
                ).fetchone()
                if same:
                    duplicates += 1
                else:
                    fresh.append(ev)
            created = 0
            if not body.dry_run:
                for ev in fresh:
                    insert_event(conn, parent, {**ev, "student_id": body.student_id, "chapter_keys": None})
                    created += 1
        return {"events": fresh, "problems": problems, "duplicates": duplicates, "created": created}

    @app.post("/api/parent/calendar/events/{event_id}/reminders")
    def mute_reminders(event_id: int, body: MuteIn, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            ev = own_event(conn, parent, event_id)
            if ev["kind"] != "exam":
                raise HTTPException(422, "Only exams have reminders")
            return reminders.set_mute(conn, event_id, body.action, today())

    # -- an exam's syllabus: read a file, match it to chapters, and show how prepared each child is --

    MAX_SYLLABUS_FILE = 5 * 1024 * 1024

    @app.post("/api/parent/calendar/syllabus/read")
    async def read_syllabus_file(file: UploadFile = File(...), parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        """Turn an uploaded syllabus (a text file or a PDF with real text) into text to look over. Nothing is
        saved. Photos and scanned pages need OCR, which isn't built yet."""
        data = await file.read(MAX_SYLLABUS_FILE + 1)
        if len(data) > MAX_SYLLABUS_FILE:
            raise HTTPException(413, "That file is too big for a syllabus (the limit is 5 MB).")
        if data.startswith(b"%PDF-"):
            from io import BytesIO

            from pypdf import PdfReader
            from pypdf.errors import PyPdfError

            try:
                reader = PdfReader(BytesIO(data))
                if reader.is_encrypted and not reader.decrypt(""):
                    raise HTTPException(422, "That PDF is locked, so it can't be read.")
                pages = len(reader.pages)
                text = "\n".join((p.extract_text() or "") for p in reader.pages[:60]).strip()
            except HTTPException:
                raise
            except (PyPdfError, ValueError, OSError, KeyError, RecursionError):
                raise HTTPException(422, "That PDF couldn't be read.") from None
            if len(text) < 20:
                raise HTTPException(422, "That PDF is a scan or a photo with no text in it. Scanned pages can't be read yet, so type or paste the syllabus instead.")
            return {"kind": "pdf", "pages": pages, "text": text[:MAX_TEXT_CHARS], "cut": len(text) > MAX_TEXT_CHARS}
        if data[:8] == b"\x89PNG\r\n\x1a\n" or data[:3] == b"\xff\xd8\xff":
            raise HTTPException(422, "Photos can't be read yet (that needs OCR). Type or paste the syllabus instead.")
        if b"\x00" in data[:8192]:
            raise HTTPException(422, "That doesn't look like a text file or a PDF.")
        try:
            text = data.decode("utf-8-sig").strip()
        except UnicodeDecodeError:
            raise HTTPException(422, "That doesn't look like a plain text file or a PDF.") from None
        if not text:
            raise HTTPException(422, "That file is empty.")
        return {"kind": "text", "pages": None, "text": text[:MAX_TEXT_CHARS], "cut": len(text) > MAX_TEXT_CHARS}

    @app.post("/api/parent/calendar/syllabus/match")
    def match_syllabus(body: SyllabusMatchIn, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        """Which chapters a syllabus names. Only suggests (no AI, nothing saved): the parent confirms."""
        if not body.text.strip():
            raise HTTPException(422, "Paste or upload the syllabus first")
        if body.subject is not None and body.subject not in SUBJECT_NAMES:
            raise HTTPException(422, "No such subject")
        with db.session(settings.db_path) as conn:
            if body.student_id is not None:
                child_of(conn, parent, body.student_id)
                grades = {r["grade"] for r in conn.execute("SELECT grade FROM students WHERE id = ?", (body.student_id,))}
            else:
                grades = {r["grade"] for r in conn.execute("SELECT grade FROM students WHERE parent_id = ?", (parent["id"],))}
            approved = approved_ids(conn)
        by_subject: dict[str, list[dict[str, Any]]] = {}
        for subj in ([body.subject] if body.subject else list(SUBJECT_NAMES)):
            chapters = [
                {"key": c.key, "chapter_no": c.chapter_no, "title": c.title,
                 "sub_topics": sorted({q["sub_topic"] for q in c.live_questions(approved)})}
                for c in bank().chapters.values()
                if c.subject == subj and c.grade in grades and c.live_questions(approved)
            ]
            if chapters:
                by_subject[subj] = chapters
        r = match_across(body.text, by_subject, body.subject)
        subject_of = {c["key"]: subj for subj, chs in by_subject.items() for c in chs}
        matched = [{**m, "subject": subject_of[m["key"]], "subject_name": SUBJECT_NAMES[subject_of[m["key"]]]} for m in r["matched"]]
        return {"matched": matched, "ambiguous": r["ambiguous"], "not_found": r["not_found"][:30], "subject_guess": r["subject_guess"],
                "subject_unclear": [{"subject": x, "subject_name": SUBJECT_NAMES[x]} for x in r["subject_unclear"]],
                "needs_subject": r["needs_subject"]}

    def preparation_view(
        conn: sqlite3.Connection, kid: sqlite3.Row, ev: sqlite3.Row, approved: set[str]
    ) -> dict[str, Any]:
        days_left = (date.fromisoformat(ev["start_date"]) - today()).days
        prep = reminders.prepare(conn, bank(), approved, kid, ev, today())
        out: dict[str, Any] = {
            "student_id": kid["id"], "first_name": kid["first_name"], "days_left": days_left, "measured": prep is not None,
        }
        if prep is None:
            return out
        out.update({
            "total": prep.total, "seen": prep.seen, "right": prep.right,
            "coverage": round(prep.coverage, 3), "accuracy": round(prep.accuracy, 3), "ready": prep.ready,
            "wanted_coverage": round(reminders.required_coverage(max(days_left, 0)), 3),
            "chapters": [
                {"key": c.key, "chapter_no": c.chapter_no, "title": c.title, "subject_name": c.subject_name,
                 "total": c.total, "seen": c.seen, "right": c.right, "status": c.status}
                for c in prep.chapters
            ],
        })
        return out

    @app.get("/api/parent/calendar/events/{event_id}/preparation")
    def event_preparation(event_id: int, parent: sqlite3.Row = Depends(current_parent)) -> list[dict[str, Any]]:
        """For each child the exam applies to: what is practised, what is left and what went badly."""
        with db.session(settings.db_path) as conn:
            ev = own_event(conn, parent, event_id)
            if ev["kind"] != "exam":
                raise HTTPException(422, "Only exams have a preparation view")
            kids = conn.execute(
                "SELECT * FROM students WHERE parent_id = ? AND (id = ? OR ? IS NULL) ORDER BY id",
                (parent["id"], ev["student_id"], ev["student_id"])).fetchall()
            approved = approved_ids(conn)
            return [preparation_view(conn, k, ev, approved) for k in kids]

    @app.get("/api/calendar/events/{event_id}/preparation")
    def my_preparation(event_id: int, student: sqlite3.Row = Depends(current_child)) -> dict[str, Any]:
        """The student's own view of the same thing."""
        with db.session(settings.db_path) as conn:
            ev = next((e for e in reminders.events_for_student(conn, student) if e["id"] == event_id and e["kind"] == "exam"), None)
            if ev is None:
                raise HTTPException(404, "No such exam")
            return preparation_view(conn, student, ev, approved_ids(conn))

    @app.get("/api/calendar")
    def student_calendar(student: sqlite3.Row = Depends(current_child)) -> list[dict[str, Any]]:
        """The child's own calendar, read only: their entries and the family's holidays."""
        with db.session(settings.db_path) as conn:
            return [event_view(conn, r, reminders_too=False) for r in reminders.events_for_student(conn, student)]

    # -- alerts: what a parent or child sees when they log in --

    def alert_owner(request: Request) -> tuple[str, sqlite3.Row]:
        role, row = current_principal(request)
        if role == "admin":
            raise HTTPException(403, "Alerts are for parents and students.")
        return role, row

    @app.get("/api/alerts")
    def list_alerts(request: Request, history: int = 0) -> list[dict[str, Any]]:
        role, row = alert_owner(request)
        days = 30 if history else None
        with db.session(settings.db_path) as conn:
            approved = approved_ids(conn)
            if role == "parent":
                reminders.generate_alerts(conn, bank(), approved, today(), parent_id=row["id"])
                return reminders.visible_alerts(conn, today(), recipient="parent", parent_id=row["id"], history_days=days)
            reminders.generate_alerts(conn, bank(), approved, today(), student_id=row["id"])
            return reminders.visible_alerts(conn, today(), recipient="child", student_id=row["id"], history_days=days)

    def own_alert_clause(role: str, row: sqlite3.Row) -> tuple[str, list[Any]]:
        if role == "parent":
            return "recipient = 'parent' AND student_id IN (SELECT id FROM students WHERE parent_id = ?)", [row["id"]]
        return "recipient = 'child' AND student_id = ?", [row["id"]]

    @app.post("/api/alerts/{alert_id}/read")
    def read_alert(alert_id: int, request: Request) -> dict[str, Any]:
        role, row = alert_owner(request)
        clause, args = own_alert_clause(role, row)
        with db.session(settings.db_path) as conn:
            cur = conn.execute(
                f"UPDATE alerts SET read_at = COALESCE(read_at, ?) WHERE id = ? AND {clause}", [db.now(), alert_id, *args])
            if cur.rowcount == 0:
                raise HTTPException(404, "No such alert")
            if role == "child":  # a child sees one reminder per exam, so reading it reads the others for that exam too
                a = conn.execute("SELECT event_id, student_id FROM alerts WHERE id = ?", (alert_id,)).fetchone()
                conn.execute("UPDATE alerts SET read_at = COALESCE(read_at, ?) WHERE event_id = ? AND student_id = ? AND recipient = 'child'",
                             (db.now(), a["event_id"], a["student_id"]))
        return {"ok": True}

    @app.post("/api/alerts/read-all")
    def read_all_alerts(request: Request) -> dict[str, Any]:
        role, row = alert_owner(request)
        clause, args = own_alert_clause(role, row)
        with db.session(settings.db_path) as conn:
            conn.execute(f"UPDATE alerts SET read_at = ? WHERE read_at IS NULL AND {clause}", [db.now(), *args])
        return {"ok": True}

    # -- the snooze / turn-off link in an email or WhatsApp message (no login: the link is the key) --

    def linked_event(conn: sqlite3.Connection, token: str) -> tuple[sqlite3.Row, date]:
        parsed = reminders.read_token(signing_key(), token)
        if parsed is None:
            raise HTTPException(404, "This link isn't valid. Open the latest reminder and use the link in it.")
        event_id, parent_id, expires = parsed
        ev = conn.execute("SELECT * FROM calendar_events WHERE id = ? AND parent_id = ?", (event_id, parent_id)).fetchone()
        if ev is None:
            raise HTTPException(404, "That exam is no longer in the calendar, so there is nothing to change.")
        return ev, expires

    def link_view(conn: sqlite3.Connection, ev: sqlite3.Row, expires: date) -> dict[str, Any]:
        who = [r["first_name"] for r in conn.execute(
            "SELECT first_name FROM students WHERE parent_id = ? AND (id = ? OR ? IS NULL) ORDER BY id",
            (ev["parent_id"], ev["student_id"], ev["student_id"]))]
        return {
            "title": ev["title"], "start_date": ev["start_date"], "end_date": ev["end_date"],
            "subject_name": SUBJECT_NAMES.get(ev["subject"]) if ev["subject"] else None, "children": who,
            "expired": today() > expires, **reminders.mute_state(conn, ev["id"], today()),
        }

    @app.get("/api/alert-action/{token}")
    def alert_action_info(token: str) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            ev, expires = linked_event(conn, token)
            return link_view(conn, ev, expires)

    @app.post("/api/alert-action/{token}")
    def alert_action_do(token: str, body: MuteIn) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            ev, expires = linked_event(conn, token)
            if today() > expires:
                raise HTTPException(409, "That exam is over, so its reminders have already stopped.")
            reminders.set_mute(conn, ev["id"], body.action, today())
            return link_view(conn, ev, expires)

    # -- a parent's notification settings --

    def notify_view(row: sqlite3.Row) -> dict[str, Any]:
        local = urlsplit(settings.public_url).hostname in {"127.0.0.1", "localhost", "::1"}
        return {
            "phone": row["phone"], "notify_email": bool(row["notify_email"]),
            "notify_whatsapp": bool(row["notify_whatsapp"]),
            "email_configured": bool(mail.configured), "whatsapp_configured": bool(chat.configured),
            "public_url": settings.public_url, "links_only_work_on_this_computer": local,
        }

    @app.get("/api/parent/notifications")
    def get_notifications(parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        return notify_view(parent)

    @app.patch("/api/parent/notifications")
    def set_notifications(body: NotifyPrefsIn, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        phone = re.sub(r"[\s-]", "", body.phone or "") or None
        if phone and not re.fullmatch(r"\+[1-9]\d{7,14}", phone):
            raise field_error("phone", "Write the number with its country code, like +919876543210.")
        if body.notify_whatsapp and not phone:
            raise field_error("phone", "Add the WhatsApp number to turn WhatsApp reminders on.")
        with db.session(settings.db_path) as conn:
            conn.execute(
                "UPDATE parents SET phone = ?, notify_email = ?, notify_whatsapp = ? WHERE id = ?",
                (phone, int(body.notify_email), int(body.notify_whatsapp), parent["id"]),
            )
            return notify_view(conn.execute("SELECT * FROM parents WHERE id = ?", (parent["id"],)).fetchone())

    @app.post("/api/parent/notifications/test")
    def test_notifications(parent: sqlite3.Row = Depends(current_parent)) -> dict[str, str]:
        """Send one test message on each channel that is on, so a parent can check it works."""
        text = "This is a test reminder from OwlMate. If you can read this, reminders will reach you here."
        out = {"email": "off", "whatsapp": "off"}
        if parent["notify_email"]:
            try:
                if not mail.configured:
                    raise MailError("Email isn't set up yet. See desktop/README.md, 'Email setup'.")
                mail.send(parent["email"], "OwlMate test reminder", text)
                out["email"] = "sent"
            except Exception as exc:  # noqa: BLE001
                out["email"] = f"failed: {exc}"
        if parent["notify_whatsapp"]:
            try:
                if not (chat.configured and parent["phone"]):
                    raise MailError("WhatsApp isn't set up yet. See desktop/README.md, 'Reminders'.")
                chat.send(parent["phone"], text)
                out["whatsapp"] = "sent"
            except Exception as exc:  # noqa: BLE001
                out["whatsapp"] = f"failed: {exc}"
        return out

    def run_reminders() -> dict[str, Any]:
        """Raise what is due for every child and send the emails and WhatsApp messages. Called every
        half hour while the app runs, and by `python -m owlmate_local send-reminders`."""
        with db.session(settings.db_path) as conn:
            made = reminders.generate_alerts(conn, bank(), approved_ids(conn), today())
            getattr(app.state, "sweep_assignments", lambda c: 0)(conn)  # due soon and overdue practice tests
            sent = reminders.deliver(conn, public_url=settings.public_url, secret=signing_key(), mail=mail,
                                     whatsapp=chat, today=today())
        return {"alerts_made": len(made), **sent}

    app.state.today = date.today  # tests replace this with a fixed day
    app.state.now = datetime.now  # the local date and time, which a test replaces with a fixed moment
    app.state.run_reminders = run_reminders

    # ---- owner area: reviewing drafted questions ---------------------------------------------
    # Questions marked "pending_review" are hidden from students until the app owner approves them
    # here. An approval is stored with a fingerprint of the question, so changing it undoes it.

    def draft_view(
        q: dict[str, Any], decided: dict[str, str], stale: set[str], bulk: set[str] = frozenset()  # type: ignore[assignment]
    ) -> dict[str, Any]:
        return {
            "approved_in_bulk": q["id"] in bulk,
            "id": q["id"], "type": q["type"], "stem": q["stem"], "options": q.get("options", []),
            "correct_answer": q["correct_answer"], "explanation": q["explanation"],
            "sub_topic": q["sub_topic"], "difficulty": q["difficulty"],
            "marking_rubric": q.get("marking_rubric") or [], "board": q.get("board", "CBSE"),
            "status": decided.get(q["id"], "pending"),
            "changed_since_approved": q["id"] in stale,
        }

    def chapter_drafts(ch: Any) -> list[dict[str, Any]]:
        return [q for q in ch.questions if is_draft(q)]

    @app.get("/api/admin/review")
    def review_overview(_: sqlite3.Row = Depends(current_admin)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            decided, _stale = review_state(conn)
            bulk = bulk_ids(conn)
        chapters_out = []
        for ch in bank().chapters.values():
            drafts = chapter_drafts(ch)
            if not drafts:
                continue
            counts = {"pending": 0, "approved": 0, "rejected": 0}
            for q in drafts:
                counts[decided.get(q["id"], "pending")] += 1
            in_bulk = sum(1 for q in drafts if q["id"] in bulk)
            chapters_out.append({**ch.summary(), "drafts": len(drafts), **counts, "approved_in_bulk": in_bulk})
        return {
            "pending_total": sum(c["pending"] for c in chapters_out),
            "approved_in_bulk_total": sum(c["approved_in_bulk"] for c in chapters_out),
            "chapters": chapters_out,
        }

    @app.get("/api/admin/review/chapters/{key}")
    def review_chapter(key: str, _: sqlite3.Row = Depends(current_admin)) -> dict[str, Any]:
        ch = bank().chapter(key)
        if ch is None or not chapter_drafts(ch):
            raise HTTPException(404, "No drafted questions in that chapter")
        with db.session(settings.db_path) as conn:
            decided, stale = review_state(conn)
            bulk = bulk_ids(conn)
        return {"chapter": ch.summary(), "questions": [draft_view(q, decided, stale, bulk) for q in chapter_drafts(ch)]}

    def record_decision(
        conn: sqlite3.Connection, admin: sqlite3.Row, qid: str, decision: str, method: str = "reviewed"
    ) -> None:
        if decision == "reset":
            conn.execute("DELETE FROM question_reviews WHERE question_id = ?", (qid,))
            return
        conn.execute(
            "INSERT INTO question_reviews (question_id, status, content_hash, admin_id, decided_at, method)"
            " VALUES (?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(question_id) DO UPDATE SET status = excluded.status,"
            " content_hash = excluded.content_hash, admin_id = excluded.admin_id,"
            " decided_at = excluded.decided_at, method = excluded.method",
            (qid, "approved" if decision == "approve" else "rejected", bank().hashes[qid], admin["id"],
             db.now(), method),
        )

    @app.post("/api/admin/review/questions/{question_id}")
    def decide_question(
        question_id: str, body: DecisionIn, admin: sqlite3.Row = Depends(current_admin)
    ) -> dict[str, Any]:
        q = bank().questions.get(question_id)
        if q is None or not is_draft(q):
            raise HTTPException(404, "That question isn't waiting for review")
        with db.session(settings.db_path) as conn:
            record_decision(conn, admin, question_id, body.decision)
            decided, stale = review_state(conn)
            bulk = bulk_ids(conn)
        return draft_view(q, decided, stale, bulk)

    @app.post("/api/admin/review/chapters/{key}/approve-pending")
    def approve_pending(key: str, admin: sqlite3.Row = Depends(current_admin)) -> dict[str, Any]:
        """Approve every question in the chapter that has no decision yet (rejected ones stay rejected)."""
        ch = bank().chapter(key)
        if ch is None or not chapter_drafts(ch):
            raise HTTPException(404, "No drafted questions in that chapter")
        approved_now = 0
        with db.session(settings.db_path) as conn:
            decided, _stale = review_state(conn)
            for q in chapter_drafts(ch):
                if q["id"] not in decided:
                    record_decision(conn, admin, q["id"], "approve", "bulk")
                    approved_now += 1
        return {"approved": approved_now}

    @app.post("/api/admin/review/approve-all")
    def approve_all(admin: sqlite3.Row = Depends(current_admin)) -> dict[str, Any]:
        """Mark every drafted question that has no decision yet as reviewed. Rejected questions stay
        rejected. Each is recorded as a *bulk* approval, so they can be told apart from the ones
        the owner actually read, and re-reviewed later."""
        approved_now = 0
        with db.session(settings.db_path) as conn:
            decided, _stale = review_state(conn)
            for ch in bank().chapters.values():
                for q in chapter_drafts(ch):
                    if q["id"] not in decided:
                        record_decision(conn, admin, q["id"], "approve", "bulk")
                        approved_now += 1
        return {"approved": approved_now}

    @app.patch("/api/parent/profile")
    def edit_parent(body: dict[str, Any], parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        values: dict[str, Any] = {}
        errors: dict[str, str] = {}
        st._names(body, st.NAME_FIELDS, values, errors)
        if errors:
            raise HTTPException(422, {"message": "Please fix the highlighted fields.", "fields": errors})
        with db.session(settings.db_path) as conn:
            conn.execute(
                "UPDATE parents SET first_name = ?, last_name = ? WHERE id = ?",
                (values["first_name"], values["last_name"], parent["id"]),
            )
            row = conn.execute("SELECT * FROM parents WHERE id = ?", (parent["id"],)).fetchone()
        return parent_session_info(row)

    # ---- owner area: backups ------------------------------------------------------------------
    # A backup holds every account on this Mac, including all families' password hashes, so only
    # the owner may make or download one.

    @app.get("/api/admin/backups")
    def list_backups(_: sqlite3.Row = Depends(current_admin)) -> list[dict[str, Any]]:
        if not settings.backup_dir.exists():
            return []
        files = sorted(settings.backup_dir.glob("owlmate-*.db"), reverse=True)
        return [{"name": f.name, "bytes": f.stat().st_size} for f in files]

    @app.post("/api/admin/backups", status_code=201)
    def make_backup(_: sqlite3.Row = Depends(current_admin)) -> dict[str, Any]:
        path = db.backup(settings.db_path, settings.backup_dir)
        return {"name": path.name, "bytes": path.stat().st_size, "folder": str(settings.backup_dir)}

    @app.get("/api/admin/backups/{name}")
    def download_backup(name: str, _: sqlite3.Row = Depends(current_admin)) -> FileResponse:
        path = settings.backup_dir / name
        if Path(name).name != name or not name.startswith("owlmate-") or not path.is_file():
            raise HTTPException(404, "No such backup")
        return FileResponse(path, media_type="application/x-sqlite3", filename=name)

    # ---- owner area: the content library -----------------------------------------------------
    # Books, question papers, worksheets, notes and links the owner adds so the question bank can
    # be improved from them. Files are kept in desktop/var/library (outside git, because textbooks
    # are copyrighted). Turning them into questions is a later step; for now they are stored,
    # checked and, for PDFs, their text is extracted and counted.

    def clean_filename(name: str | None) -> str:
        base = os.path.basename((name or "").replace("\\", "/")).strip()
        base = re.sub(r"[^A-Za-z0-9._ ()-]", "_", base)[:120].strip(" .")
        return base or "upload"

    def sniff_type(path: Path) -> tuple[str, str] | None:
        """What a file really is, from its first bytes: (extension, mime type), or None."""
        with path.open("rb") as f:
            head = f.read(16)
        if head.startswith(b"%PDF-"):
            return "pdf", "application/pdf"
        if head.startswith(b"\x89PNG\r\n\x1a\n"):
            return "png", "image/png"
        if head[:3] == b"\xff\xd8\xff":
            return "jpg", "image/jpeg"
        if path.stat().st_size <= 10 * 1024 * 1024:
            data = path.read_bytes()
            if b"\x00" not in data[:8192]:
                try:
                    data.decode("utf-8")
                    return "txt", "text/plain"
                except UnicodeDecodeError:
                    return None
        return None

    def read_pdf(path: Path, text_path: Path) -> tuple[int | None, int | None, str]:
        """(pages, characters of text, status). Saves the text next to the PDF for later steps."""
        from pypdf import PdfReader
        from pypdf.errors import PyPdfError

        try:
            reader = PdfReader(str(path))
            if reader.is_encrypted and not reader.decrypt(""):
                return None, None, "unreadable"
            pages = len(reader.pages)
            chunks = [(page.extract_text() or "") for page in reader.pages[:3000]]
        except (PyPdfError, ValueError, OSError, KeyError, RecursionError):
            return None, None, "unreadable"
        text = "\n\n".join(chunks)
        text_path.write_text(text, encoding="utf-8")
        status = "text_ready" if len(text) >= MIN_TEXT_PER_PAGE * max(pages, 1) else "needs_ocr"
        return pages, len(text), status

    def library_form_errors(
        kind: str | None, title: str, grade: str | None, subject: str | None, chapter: str | None,
        notes: str,
    ) -> tuple[dict[str, Any], dict[str, str]]:
        errors: dict[str, str] = {}
        vals: dict[str, Any] = {}
        title = st.clean(title)
        if not title:
            errors["title"] = "A title is needed."
        elif len(title) > 200:
            errors["title"] = "That title is too long (at most 200 characters)."
        vals["title"] = title
        vals["grade"] = None
        if st.clean(grade):
            try:
                g = int(str(grade))
                if not 1 <= g <= 12:
                    raise ValueError
                vals["grade"] = g
            except ValueError:
                errors["grade"] = "Choose a grade from 1 to 12."
        subject = st.clean(subject)
        if subject and subject not in SUBJECT_NAMES:
            errors["subject"] = "Choose a subject from the list."
        vals["subject"] = subject or None
        vals["chapter_no"] = None
        if st.clean(chapter):
            try:
                c = int(str(chapter))
                if c < 1:
                    raise ValueError
                vals["chapter_no"] = c
            except ValueError:
                errors["chapter_no"] = "A chapter number is a whole number, 1 or more."
        notes = (notes or "").strip()
        if len(notes) > 1000:
            errors["notes"] = "Notes are too long (at most 1000 characters)."
        vals["notes"] = notes or None
        vals["kind"] = kind
        return vals, errors

    def source_view(r: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": r["id"], "kind": r["kind"], "kind_name": LIBRARY_KINDS[r["kind"]], "title": r["title"],
            "grade": r["grade"], "subject": r["subject"],
            "subject_name": SUBJECT_NAMES.get(r["subject"]) if r["subject"] else None,
            "chapter_no": r["chapter_no"], "file_name": r["file_name"], "bytes": r["bytes"],
            "url": r["url"], "pages": r["pages"], "text_chars": r["text_chars"], "status": r["status"],
            "notes": r["notes"], "created_at": r["created_at"],
            "exam_year": r["exam_year"], "exam_name": r["exam_name"], "school": r["school"],
            "total_marks": r["total_marks"],
            "has_answer_key": None if r["has_answer_key"] is None else bool(r["has_answer_key"]),
            "via": r["via"], "capture_batch": r["capture_batch"], "page_no": r["page_no"],
            "parent_id": r["parent_id"],
            "make_layout": bool(r["make_layout"]),
            "layout": json.loads(r["layout"]) if r["layout"] else None,
            "from_parent": (
                f"{r['parent_first']} {r['parent_last']}".strip() if "parent_first" in r.keys() and r["parent_first"] else None
            ),
        }

    @app.get("/api/admin/summary")
    def admin_summary(_: sqlite3.Row = Depends(current_admin)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            decided, _stale = review_state(conn)
            sources = conn.execute("SELECT kind, status, COUNT(*) AS n FROM content_sources GROUP BY kind, status").fetchall()
        drafts = [q for ch in bank().chapters.values() for q in ch.questions if is_draft(q)]
        counts = {"pending": 0, "approved": 0, "rejected": 0}
        for q in drafts:
            counts[decided.get(q["id"], "pending")] += 1
        with db.session(settings.db_path) as conn:
            in_bulk = len({q["id"] for q in drafts} & bulk_ids(conn))
        with db.session(settings.db_path) as conn:
            open_reports = conn.execute("SELECT COUNT(*) FROM question_feedback WHERE status = 'open'").fetchone()[0]
            new_feedback = conn.execute("SELECT COUNT(*) FROM app_feedback WHERE status = 'new'").fetchone()[0]
            access_requests = conn.execute("SELECT COUNT(*) FROM library_access WHERE status = 'requested'").fetchone()[0]
        return {
            "reports": {"open": open_reports},
            "feedback": {"new": new_feedback},
            "review": {"drafts": len(drafts), **counts, "approved_in_bulk": in_bulk},
            "library": {
                "total": sum(r["n"] for r in sources),
                "needs_ocr": sum(r["n"] for r in sources if r["status"] == "needs_ocr"),
                "by_kind": {k: sum(r["n"] for r in sources if r["kind"] == k) for k in LIBRARY_KINDS},
                "access_requests": access_requests,
            },
        }

    def report_view(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
        q = bank().questions.get(row["question_id"])
        who = conn.execute("SELECT first_name, grade FROM students WHERE id = ?", (row["student_id"],)).fetchone()
        ch = bank().chapter(chapter_key(q["grade"], q["subject"], q["chapter_no"])) if q else None
        same = conn.execute(
            "SELECT COUNT(*) FROM question_feedback WHERE question_id = ? AND kind = ? AND status = 'open'",
            (row["question_id"], row["kind"]),
        ).fetchone()[0]
        held = conn.execute("SELECT * FROM question_withheld WHERE question_id = ?", (row["question_id"],)).fetchone()
        withheld = held is not None and bank().hashes.get(row["question_id"]) == held["content_hash"]
        return {
            "id": row["id"], "kind": row["kind"], "text": row["text"], "status": row["status"],
            "decision": row["decision"], "action": row["action"],
            "created_at": row["created_at"], "resolved_at": row["resolved_at"], "owner_note": row["owner_note"],
            "reporter": {"first_name": who["first_name"], "grade": who["grade"]} if who else None,
            "context": json.loads(row["context"]) if row["context"] else None,
            "open_for_question": same,
            "withheld": withheld,
            "changed_since": q is not None and bank().hashes.get(row["question_id"]) != row["content_hash"],
            "question": None if q is None else {
                "id": q["id"], "stem": q["stem"], "options": q.get("options", []),
                "correct_answer": q["correct_answer"], "explanation": q["explanation"],
                "sub_topic": q["sub_topic"], "difficulty": q["difficulty"],
                "subject_name": SUBJECT_NAMES.get(q["subject"], q["subject"]),
                "chapter_no": q["chapter_no"], "chapter_title": ch.title if ch else None,
                "chapter_key": ch.key if ch else None,
            },
        }

    @app.get("/api/admin/reports")
    def reports_list(
        status: Literal["open", "accepted", "rejected", "earlier", "resolved", "all"] = "open",
        _: sqlite3.Row = Depends(current_admin),
    ) -> list[dict[str, Any]]:
        where = {
            "open": "WHERE status = 'open'", "accepted": "WHERE decision = 'accepted'", "rejected": "WHERE decision = 'rejected'",
            "earlier": "WHERE status = 'resolved' AND decision IS NULL",  # dealt with before accept/reject existed
            "resolved": "WHERE status = 'resolved'", "all": "",
        }[status]
        with db.session(settings.db_path) as conn:
            rows = conn.execute(
                f"SELECT * FROM question_feedback {where} ORDER BY (kind = 'incorrect') DESC, id DESC LIMIT 500").fetchall()
            return [report_view(conn, r) for r in rows]

    @app.post("/api/admin/reports/{report_id}/decide")
    def report_decide(
        report_id: int, body: DecideReportIn, admin: sqlite3.Row = Depends(current_admin)
    ) -> dict[str, Any]:
        """Accept or reject a student's report. Accepting takes the question out of practice (until it is edited
        or released) and closes the same kind of report from other students; the students are told either way."""
        note = body.note.strip() or None
        with db.session(settings.db_path) as conn:
            row = conn.execute("SELECT * FROM question_feedback WHERE id = ?", (report_id,)).fetchone()
            if row is None:
                raise HTTPException(404, "No such report")
            if row["status"] != "open":
                raise HTTPException(409, "That report has already been dealt with.")
            qid = row["question_id"]
            if body.decision == "accepted":
                if qid in bank().questions:
                    conn.execute(
                        "INSERT INTO question_withheld (question_id, content_hash, reason, report_id, admin_id, created_at)"
                        " VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(question_id) DO UPDATE SET content_hash = excluded.content_hash,"
                        " reason = excluded.reason, report_id = excluded.report_id, admin_id = excluded.admin_id,"
                        " created_at = excluded.created_at",
                        (qid, bank().hashes[qid], row["kind"], report_id, admin["id"], db.now()))
                action = ("Taken out of practice until the question is corrected."
                          if row["kind"] == "incorrect" else "Taken out of practice because it is outside the syllabus.")
                targets = [r for r in conn.execute(
                    "SELECT * FROM question_feedback WHERE question_id = ? AND kind = ? AND status = 'open' ORDER BY id",
                    (qid, row["kind"]))]
            else:
                action = "The question was kept as it is."
                targets = [row]
            for t in targets:
                conn.execute(
                    "UPDATE question_feedback SET status = 'resolved', decision = ?, action = ?, resolved_at = ?,"
                    " resolved_by = ?, owner_note = ? WHERE id = ?",
                    (body.decision, action if t["id"] == report_id else f"Same as report {report_id}: {action}",
                     db.now(), admin["id"], note, t["id"]))
                stem = bank().questions[qid]["stem"][:80] if qid in bank().questions else qid
                said = ("The app owner accepted your report" if body.decision == "accepted" else "The app owner looked at your report")
                detail = ("They agreed, and " + action[0].lower() + action[1:] if body.decision == "accepted"
                          else "They decided the question is fine as it is.")
                stars = 0
                if body.decision == "accepted" and t["student_id"] is not None:
                    stars = rewards.on_report_accepted(conn, t["student_id"], t["id"], today=today(), now=db.now())
                make_notice(conn, "child", "report_decided", t["id"], said,
                            f"About “{stem}”: {detail}" + (f" Their note: {note}" if note else "")
                            + (f" You earned {stars} stars." if stars else "") + " Thank you for helping.",
                            student_id=t["student_id"])
            return report_view(conn, conn.execute("SELECT * FROM question_feedback WHERE id = ?", (report_id,)).fetchone())

    @app.post("/api/admin/withheld/{question_id}/release")
    def withheld_release(question_id: str, _: sqlite3.Row = Depends(current_admin)) -> dict[str, Any]:
        """Put a question taken out of practice back in, without editing it."""
        with db.session(settings.db_path) as conn:
            cur = conn.execute("DELETE FROM question_withheld WHERE question_id = ?", (question_id,))
            if cur.rowcount == 0:
                raise HTTPException(404, "That question isn't taken out of practice.")
        return {"ok": True}

    # -- notices: the owner's "a student sent a report" and a student's "your report was decided" --

    def notice_view(r: sqlite3.Row) -> dict[str, Any]:
        return {"id": r["id"], "kind": r["kind"], "title": r["title"], "body": r["body"], "report_id": r["report_id"],
                "assignment_id": r["assignment_id"],
                "created_at": r["created_at"], "read": r["read_at"] is not None}

    def notice_scope(request: Request) -> tuple[str, int | None]:
        role, row = current_principal(request)
        if role == "admin":
            return "recipient = 'admin'", None
        if role == "child":
            return "recipient = 'child' AND student_id = ?", row["id"]
        if role == "parent":
            return "recipient = 'parent' AND parent_id = ?", row["id"]
        raise HTTPException(403, "Notices are for students, parents and the app owner.")

    @app.get("/api/notices")
    def list_notices(request: Request, history: int = 0) -> list[dict[str, Any]]:
        clause, arg = notice_scope(request)
        # history=1: the last 30 days, read ones too, so a notice does not vanish once it has been opened
        window = ("created_at >= ?", (datetime.now(timezone.utc) - timedelta(days=30)).isoformat(timespec="seconds")) if history else ("read_at IS NULL", None)
        with db.session(settings.db_path) as conn:
            getattr(app.state, "sweep_assignments", lambda c: 0)(conn)  # the bell asks often, so "due soon" and "overdue" appear on time
            rows = conn.execute(
                f"SELECT * FROM notices WHERE {clause} AND {window[0]} ORDER BY id DESC LIMIT 100",
                tuple(x for x in (arg, window[1]) if x is not None)).fetchall()
        return [notice_view(r) for r in rows]

    @app.post("/api/notices/{notice_id}/read")
    def read_notice(notice_id: int, request: Request) -> dict[str, Any]:
        clause, arg = notice_scope(request)
        with db.session(settings.db_path) as conn:
            cur = conn.execute(
                f"UPDATE notices SET read_at = COALESCE(read_at, ?) WHERE id = ? AND {clause}",
                [db.now(), notice_id, *([] if arg is None else [arg])])
            if cur.rowcount == 0:
                raise HTTPException(404, "No such notice")
        return {"ok": True}

    @app.post("/api/notices/read-all")
    def read_all_notices(request: Request) -> dict[str, Any]:
        clause, arg = notice_scope(request)
        with db.session(settings.db_path) as conn:
            conn.execute(f"UPDATE notices SET read_at = ? WHERE read_at IS NULL AND {clause}", [db.now(), *([] if arg is None else [arg])])
        return {"ok": True}

    @app.get("/api/admin/library")
    def library_list(_: sqlite3.Row = Depends(current_admin)) -> list[dict[str, Any]]:
        with db.session(settings.db_path) as conn:
            rows = conn.execute(
                "SELECT cs.*, p.first_name AS parent_first, p.last_name AS parent_last FROM content_sources cs"
                " LEFT JOIN parents p ON p.id = cs.parent_id ORDER BY cs.id DESC").fetchall()
            reading = app.state.kb_status(conn)
        return [{**source_view(r), "knowledge": reading.get(r["id"])} for r in rows]

    def paper_details(
        exam_year: str, exam_name: str, school: str, total_marks: str, has_answer_key: str, via: str,
        capture_batch: str, page_no: str, make_layout: str = "",
    ) -> tuple[dict[str, Any], dict[str, str]]:
        """The extra details of a past paper or worksheet. All optional, but checked if given."""
        errors: dict[str, str] = {}
        vals: dict[str, Any] = {}

        def whole(name: str, raw: str, low: int, high: int, message: str) -> None:
            vals[name] = None
            if st.clean(raw):
                try:
                    n = int(str(raw).strip())
                    if not low <= n <= high:
                        raise ValueError
                    vals[name] = n
                except ValueError:
                    errors[name] = message

        whole("exam_year", exam_year, 1990, date.today().year + 1, "Write the year of the exam, like 2025.")
        whole("total_marks", total_marks, 1, 1000, "Total marks is a whole number from 1 to 1000.")
        whole("page_no", page_no, 1, 500, "Page number is a whole number.")
        name, sch = st.clean(exam_name), st.clean(school)
        if len(name) > 100:
            errors["exam_name"] = "Keep the exam name under 100 characters."
        if len(sch) > 120:
            errors["school"] = "Keep the school name under 120 characters."
        vals["exam_name"], vals["school"] = name or None, sch or None
        key = st.clean(has_answer_key).lower()
        vals["has_answer_key"] = {"yes": 1, "true": 1, "1": 1, "no": 0, "false": 0, "0": 0}.get(key) if key else None
        if key and vals["has_answer_key"] is None:
            errors["has_answer_key"] = "Say yes or no."
        vals["via"] = "camera" if st.clean(via).lower() == "camera" else "upload"
        batch = st.clean(capture_batch)
        if batch and not re.fullmatch(r"[0-9a-f]{8,32}", batch):
            errors["capture_batch"] = "That group id isn't valid."
        vals["capture_batch"] = batch or None
        vals["make_layout"] = 1 if st.clean(make_layout).lower() in ("yes", "true", "1", "on") else 0
        return vals, errors

    def save_upload(
        request: Request | None, file: Any, *, limit: int, kind: str, vals: dict[str, Any], paper: dict[str, Any],
        admin_id: int | None = None, parent_id: int | None = None, consent_version: str | None = None,
        reveal_duplicate: bool = True,
    ) -> sqlite3.Row:
        """Check an uploaded file by its own bytes, keep it in the library folder and record it."""
        declared = request.headers.get("content-length") if request is not None else None
        if declared and declared.isdigit() and int(declared) > limit + 1_000_000:
            raise HTTPException(413, f"That file is too big (the limit is {limit // (1024 * 1024)} MB).")
        original = clean_filename(file.filename)
        settings.library_dir.mkdir(parents=True, exist_ok=True)
        incoming = settings.library_dir / f".incoming-{secrets.token_hex(8)}"
        sha = hashlib.sha256()
        size = 0
        try:
            with incoming.open("wb") as out:
                while chunk := file.file.read(1024 * 1024):
                    size += len(chunk)
                    if size > limit:
                        raise HTTPException(413, f"That file is too big (the limit is {limit // (1024 * 1024)} MB).")
                    sha.update(chunk)
                    out.write(chunk)
            if size == 0:
                raise HTTPException(422, {"message": "That file is empty.", "fields": {"file": "That file is empty."}})
            kind_of = sniff_type(incoming)
            if kind_of is None:
                raise HTTPException(422, {
                    "message": "That file type isn't supported. Upload a PDF, a PNG or JPG picture, or a plain text file.",
                    "fields": {"file": "Upload a PDF, PNG, JPG or plain text file."},
                })
            ext, mime = kind_of
            digest = sha.hexdigest()
            folder = settings.library_dir / digest[:2]
            folder.mkdir(parents=True, exist_ok=True)
            dest = folder / f"{digest}.{ext}"
            with db.session(settings.db_path) as conn:
                dup = conn.execute("SELECT title FROM content_sources WHERE sha256 = ?", (digest,)).fetchone()
            if dup is not None:
                said = (f"That exact file is already in the library as “{dup['title']}”." if reveal_duplicate
                        else "That exact file has already been shared.")
                raise HTTPException(409, {"message": said, "fields": {"file": "That file is already in the library."}})
            os.replace(incoming, dest)
        finally:
            incoming.unlink(missing_ok=True)

        pages = chars = None
        if ext == "pdf":
            pages, chars, status = read_pdf(dest, dest.with_name(f"{digest}.extracted.txt"))
        elif ext == "txt":
            chars, status = len(dest.read_text(encoding="utf-8")), "text_ready"
        else:
            pages, status = 1, "needs_ocr"  # a picture: its words need OCR before they can be used
        with db.session(settings.db_path) as conn:
            cur = conn.execute(
                "INSERT INTO content_sources (kind, title, grade, subject, chapter_no, file_name, stored_as,"
                " mime, bytes, sha256, pages, text_chars, status, notes, admin_id, created_at, parent_id,"
                " consent_version, exam_year, exam_name, school, total_marks, has_answer_key, via, capture_batch,"
                " page_no, make_layout) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (kind, vals["title"], vals["grade"], vals["subject"], vals["chapter_no"], original,
                 f"{digest[:2]}/{digest}.{ext}", mime, size, digest, pages, chars, status, vals["notes"],
                 admin_id, db.now(), parent_id, consent_version, paper["exam_year"], paper["exam_name"],
                 paper["school"], paper["total_marks"], paper["has_answer_key"], paper["via"],
                 paper["capture_batch"], paper["page_no"], paper["make_layout"]),
            )
            if paper["make_layout"] and status == "text_ready":
                # a paper with real text: its layout can be read now, on this computer (a scan is read when it is read by Claude)
                text_file = dest if ext == "txt" else dest.with_name(f"{digest}.extracted.txt")
                found = paper_template.analyse_text(text_file.read_text(encoding="utf-8", errors="replace")) if text_file.is_file() else None
                if found:
                    conn.execute("UPDATE content_sources SET layout = ? WHERE id = ?", (json.dumps(found), cur.lastrowid))
            row = conn.execute("SELECT * FROM content_sources WHERE id = ?", (cur.lastrowid,)).fetchone()
        getattr(app.state, "kick_auto", lambda: None)()  # a paper may now be ready to read (see knowledge_routes)
        return row

    @app.post("/api/admin/library/files", status_code=201)
    def library_upload(
        request: Request,
        file: UploadFile = File(...),
        kind: str = Form(...),
        title: str = Form(""),
        grade: str = Form(""),
        subject: str = Form(""),
        chapter_no: str = Form(""),
        notes: str = Form(""),
        exam_year: str = Form(""),
        exam_name: str = Form(""),
        school: str = Form(""),
        total_marks: str = Form(""),
        has_answer_key: str = Form(""),
        make_layout: str = Form(""),
        via: str = Form("upload"),
        capture_batch: str = Form(""),
        page_no: str = Form(""),
        admin: sqlite3.Row = Depends(current_admin),
    ) -> dict[str, Any]:
        original = clean_filename(file.filename)
        vals, errors = library_form_errors(kind, title or Path(original).stem, grade, subject, chapter_no, notes)
        paper, paper_errors = paper_details(exam_year, exam_name, school, total_marks, has_answer_key, via, capture_batch, page_no, make_layout)
        errors.update(paper_errors)
        if kind not in LIBRARY_KINDS or kind == "link":
            errors["kind"] = "Choose what kind of material this is."
        if errors:
            raise HTTPException(422, {"message": "Please fix the highlighted fields.", "fields": errors})
        row = save_upload(request, file, limit=settings.max_upload_bytes, kind=kind, vals=vals, paper=paper, admin_id=admin["id"])
        return source_view(row)

    ZIP_MAX_MEMBERS = 200
    ZIP_MAX_UNPACKED = 500 * 1024 * 1024  # everything inside, added up

    class ZipMember:
        """A file inside a zip, shaped like an upload so save_upload can treat it the same way."""

        def __init__(self, name: str, stream: Any) -> None:
            self.filename, self.file = name, stream

    def import_zip(
        request: Request, archive: UploadFile, *, zip_limit: int, member_limit: int, room: int | None, kind: str,
        vals: dict[str, Any], title: str, paper: dict[str, Any], **who: Any,
    ) -> dict[str, Any]:
        """Add every usable file in a zip, one by one. Nothing is unpacked to disk by name: each file's
        bytes are streamed through the same checks as a normal upload, so folder tricks do nothing.
        Returns what was added and what was left out, with the reason."""
        import zipfile

        declared = request.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > zip_limit + 1_000_000:
            raise HTTPException(413, f"That zip is too big (the limit is {zip_limit // (1024 * 1024)} MB).")
        settings.library_dir.mkdir(parents=True, exist_ok=True)
        holder = settings.library_dir / f".incoming-{secrets.token_hex(8)}.zip"
        added: list[sqlite3.Row] = []
        skipped: list[dict[str, str]] = []
        try:
            size = 0
            with holder.open("wb") as out:
                while chunk := archive.file.read(1024 * 1024):
                    size += len(chunk)
                    if size > zip_limit:
                        raise HTTPException(413, f"That zip is too big (the limit is {zip_limit // (1024 * 1024)} MB).")
                    out.write(chunk)
            with holder.open("rb") as f:
                if f.read(4) not in (b"PK\x03\x04", b"PK\x05\x06"):  # a zip with files, or an empty one
                    raise HTTPException(422, {"message": "That isn't a zip file.", "fields": {"file": "That isn't a zip file."}})
            try:
                zf = zipfile.ZipFile(holder)
            except zipfile.BadZipFile:
                raise HTTPException(422, {"message": "That zip file is damaged and can't be opened.", "fields": {"file": "That zip is damaged."}}) from None
            with zf:
                infos = [i for i in zf.infolist() if not i.is_dir()]
                if len(infos) > ZIP_MAX_MEMBERS:
                    raise HTTPException(422, {"message": f"That zip holds {len(infos)} files; the most allowed is {ZIP_MAX_MEMBERS}. Split it into smaller zips.",
                                              "fields": {"file": f"More than {ZIP_MAX_MEMBERS} files."}})
                if sum(i.file_size for i in infos) > ZIP_MAX_UNPACKED:
                    raise HTTPException(422, {"message": "Everything in that zip adds up to too much once unpacked.", "fields": {"file": "Too big once unpacked."}})
                for info in infos:
                    shown = clean_filename(info.filename.replace("\\", "/"))
                    parts = [p for p in info.filename.replace("\\", "/").split("/") if p]
                    if not parts or parts[0] == "__MACOSX" or any(p.startswith(".") and p != ".." for p in parts):
                        continue  # Mac and editor leftovers, not real files
                    if ".." in parts:
                        skipped.append({"name": shown, "reason": "Its path leads outside the zip, so it was not opened."})
                    elif info.flag_bits & 0x1:
                        skipped.append({"name": shown, "reason": "It is password-protected."})
                    elif (info.external_attr >> 28) == 0xA:
                        skipped.append({"name": shown, "reason": "It is a shortcut, not a real file."})
                    elif room is not None and len(added) >= room:
                        skipped.append({"name": shown, "reason": "The limit on added files was reached."})
                    elif info.file_size > member_limit:
                        skipped.append({"name": shown, "reason": f"It is over {member_limit // (1024 * 1024)} MB."})
                    else:
                        member_vals = dict(vals)
                        member_vals["title"] = f"{title}: {Path(shown).stem}" if title else Path(shown).stem
                        try:
                            with zf.open(info) as stream:
                                added.append(save_upload(
                                    None, ZipMember(parts[-1], stream), limit=member_limit, kind=kind,
                                    vals=member_vals, paper=paper, **who))
                        except HTTPException as exc:
                            detail = exc.detail
                            reason = detail.get("message") if isinstance(detail, dict) else str(detail)
                            skipped.append({"name": shown, "reason": reason or "It couldn't be added."})
                        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError):
                            skipped.append({"name": shown, "reason": "It is damaged or uses a zip feature the app can't read."})
        finally:
            holder.unlink(missing_ok=True)
        if not added and not skipped:
            raise HTTPException(422, {"message": "That zip has no files in it.", "fields": {"file": "Nothing inside."}})
        return {"added": [source_view(r) for r in added], "skipped": skipped}

    @app.post("/api/admin/library/zip", status_code=201)
    def library_upload_zip(
        request: Request,
        file: UploadFile = File(...),
        kind: str = Form(...),
        title: str = Form(""),
        grade: str = Form(""),
        subject: str = Form(""),
        chapter_no: str = Form(""),
        notes: str = Form(""),
        exam_year: str = Form(""),
        exam_name: str = Form(""),
        school: str = Form(""),
        total_marks: str = Form(""),
        has_answer_key: str = Form(""),
        make_layout: str = Form(""),
        admin: sqlite3.Row = Depends(current_admin),
    ) -> dict[str, Any]:
        """A zip of books, papers or notes: every file in it is added as its own item."""
        vals, errors = library_form_errors(kind, "x", grade, subject, chapter_no, notes)
        paper, paper_errors = paper_details(exam_year, exam_name, school, total_marks, has_answer_key, "upload", "", "", make_layout)
        errors.update(paper_errors)
        if kind not in LIBRARY_KINDS or kind == "link":
            errors["kind"] = "Choose what kind of material this is."
        if errors:
            raise HTTPException(422, {"message": "Please fix the highlighted fields.", "fields": errors})
        limit = settings.max_upload_bytes
        return import_zip(request, file, zip_limit=limit * 4, member_limit=limit, room=None, kind=kind, vals=vals,
                          title=st.clean(title), paper=paper, admin_id=admin["id"])

    @app.post("/api/admin/library/links", status_code=201)
    def library_add_link(body: LinkIn, admin: sqlite3.Row = Depends(current_admin)) -> dict[str, Any]:
        vals, errors = library_form_errors(
            "link", body.title, str(body.grade or ""), body.subject, str(body.chapter_no or ""), body.notes
        )
        url = body.url.strip()
        parts = urlsplit(url)
        if (parts.scheme not in {"http", "https"} or not parts.hostname or parts.username
                or parts.password or re.search(r"\s", url)):
            errors["url"] = "Enter a web address that starts with http:// or https://."
        if errors:
            raise HTTPException(422, {"message": "Please fix the highlighted fields.", "fields": errors})
        with db.session(settings.db_path) as conn:
            if conn.execute("SELECT 1 FROM content_sources WHERE url = ?", (url,)).fetchone():
                raise HTTPException(409, {
                    "message": "That link is already in the library.",
                    "fields": {"url": "That link is already in the library."},
                })
            cur = conn.execute(
                "INSERT INTO content_sources (kind, title, grade, subject, chapter_no, url, status, notes,"
                " admin_id, created_at) VALUES ('link', ?, ?, ?, ?, ?, 'link_saved', ?, ?, ?)",
                (vals["title"], vals["grade"], vals["subject"], vals["chapter_no"], url, vals["notes"],
                 admin["id"], db.now()),
            )
            row = conn.execute("SELECT * FROM content_sources WHERE id = ?", (cur.lastrowid,)).fetchone()
        return source_view(row)

    def stored_path(r: sqlite3.Row) -> Path | None:
        if not r["stored_as"]:
            return None
        path = (settings.library_dir / r["stored_as"]).resolve()
        return path if settings.library_dir.resolve() in path.parents else None

    @app.get("/api/admin/library/{source_id}/file")
    def library_download(source_id: int, _: sqlite3.Row = Depends(current_admin)) -> FileResponse:
        with db.session(settings.db_path) as conn:
            r = conn.execute("SELECT * FROM content_sources WHERE id = ?", (source_id,)).fetchone()
        path = stored_path(r) if r is not None else None
        if r is None or path is None or not path.is_file():
            raise HTTPException(404, "No such file")
        return FileResponse(path, media_type=r["mime"], filename=r["file_name"])

    @app.delete("/api/admin/library/{source_id}", status_code=204)
    def library_delete(source_id: int, _: sqlite3.Row = Depends(current_admin)) -> None:
        with db.session(settings.db_path) as conn:
            r = conn.execute("SELECT * FROM content_sources WHERE id = ?", (source_id,)).fetchone()
            if r is None:
                raise HTTPException(404, "No such item")
            conn.execute("DELETE FROM content_sources WHERE id = ?", (source_id,))
        path = stored_path(r)
        if path is not None:
            path.unlink(missing_ok=True)
            path.with_name(f"{r['sha256']}.extracted.txt").unlink(missing_ok=True)

    # ---- parents adding to the content library (needs consent, then the owner's approval) --------

    PARENT_UPLOAD_LIMIT = 25 * 1024 * 1024
    PARENT_UPLOAD_COUNT = 300
    PARENT_KINDS = {
        "question_paper": "Previous-year paper or question paper", "worksheet": "Worksheet",
        "textbook": "Book or textbook (PDF)", "notes": "Notes or other material",
    }

    def log_access(conn: sqlite3.Connection, parent_id: int, event: str, *, version: str | None = None,
                   admin_id: int | None = None, note: str | None = None) -> None:
        conn.execute(
            "INSERT INTO library_access_log (parent_id, event, consent_version, by_admin, note, at) VALUES (?, ?, ?, ?, ?, ?)",
            (parent_id, event, version, admin_id, note, db.now()),
        )

    def access_view(conn: sqlite3.Connection, parent: sqlite3.Row) -> dict[str, Any]:
        row = conn.execute("SELECT * FROM library_access WHERE parent_id = ?", (parent["id"],)).fetchone()
        uploads = conn.execute("SELECT COUNT(*) FROM content_sources WHERE parent_id = ?", (parent["id"],)).fetchone()[0]
        status = row["status"] if row else None
        current = bool(row) and row["consent_version"] == consent.VERSION
        return {
            "status": status,
            "consent": consent.view(),
            "consent_current": current,  # false when they agreed to older wording
            "consented_at": row["consented_at"] if row else None,
            "agreed_version": row["consent_version"] if row else None,
            "decided_at": row["decided_at"] if row else None,
            "owner_note": row["owner_note"] if row else None,
            "can_request": status in (None, "withdrawn") or (status in ("requested", "approved") and not current),
            "can_upload": status == "approved" and current,
            "uploads": uploads,
            "kinds": [{"value": k, "label": v} for k, v in PARENT_KINDS.items()],
        }

    @app.get("/api/parent/library/access")
    def library_access_status(parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            return access_view(conn, parent)

    @app.post("/api/parent/library/access")
    def library_access_request(body: AccessIn, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        """The parent agrees to the wording (every box ticked) and asks for access. Their answer is saved
        with the exact text they were shown. The app owner then decides."""
        missing = [c["id"] for c in consent.CHECKS if c["id"] not in set(body.agreed)]
        if missing:
            raise HTTPException(422, {
                "message": "Please tick both boxes to agree. Without your agreement nothing can be shared.",
                "fields": {"agreed": "Tick both boxes to agree."},
            })
        with db.session(settings.db_path) as conn:
            row = conn.execute("SELECT * FROM library_access WHERE parent_id = ?", (parent["id"],)).fetchone()
            now = db.now()
            if row is None or row["status"] == "withdrawn":
                conn.execute(
                    "INSERT INTO library_access (parent_id, status, consent_version, consent_text, consented_at, requested_at,"
                    " updated_at) VALUES (?, 'requested', ?, ?, ?, ?, ?) ON CONFLICT(parent_id) DO UPDATE SET"
                    " status = 'requested', consent_version = excluded.consent_version, consent_text = excluded.consent_text,"
                    " consented_at = excluded.consented_at, requested_at = excluded.requested_at, decided_at = NULL,"
                    " decided_by = NULL, owner_note = NULL, updated_at = excluded.updated_at",
                    (parent["id"], consent.VERSION, consent.text(), now, now, now),
                )
                log_access(conn, parent["id"], "consented", version=consent.VERSION)
            elif row["status"] in ("requested", "approved") and row["consent_version"] != consent.VERSION:
                conn.execute(
                    "UPDATE library_access SET consent_version = ?, consent_text = ?, consented_at = ?, updated_at = ?"
                    " WHERE parent_id = ?", (consent.VERSION, consent.text(), now, now, parent["id"]))
                log_access(conn, parent["id"], "reconsented", version=consent.VERSION)
            elif row["status"] in ("denied", "revoked"):
                raise HTTPException(409, "The app owner has already decided about sharing. Please ask them.")
            # already requested or approved on the current wording: nothing to change
            return access_view(conn, parent)

    @app.delete("/api/parent/library/access")
    def library_access_withdraw(parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        """Take the consent back. New sharing stops at once; what was shared stays for the owner to deal with."""
        with db.session(settings.db_path) as conn:
            row = conn.execute("SELECT * FROM library_access WHERE parent_id = ?", (parent["id"],)).fetchone()
            if row is None or row["status"] not in ("requested", "approved"):
                raise HTTPException(409, "There is no consent to withdraw.")
            conn.execute("UPDATE library_access SET status = 'withdrawn', updated_at = ? WHERE parent_id = ?", (db.now(), parent["id"]))
            log_access(conn, parent["id"], "withdrawn", version=row["consent_version"])
            return access_view(conn, parent)

    @app.get("/api/parent/library/uploads")
    def library_my_uploads(parent: sqlite3.Row = Depends(current_parent)) -> list[dict[str, Any]]:
        with db.session(settings.db_path) as conn:
            rows = conn.execute("SELECT * FROM content_sources WHERE parent_id = ? ORDER BY id DESC", (parent["id"],)).fetchall()
        return [source_view(r) for r in rows]

    @app.post("/api/parent/library/uploads", status_code=201)
    def library_parent_upload(
        request: Request,
        file: UploadFile = File(...),
        kind: str = Form(...),
        title: str = Form(""),
        grade: str = Form(""),
        subject: str = Form(""),
        notes: str = Form(""),
        exam_year: str = Form(""),
        exam_name: str = Form(""),
        school: str = Form(""),
        total_marks: str = Form(""),
        has_answer_key: str = Form(""),
        make_layout: str = Form(""),
        via: str = Form("upload"),
        capture_batch: str = Form(""),
        page_no: str = Form(""),
        parent: sqlite3.Row = Depends(current_parent),
    ) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            access = access_view(conn, parent)
            mine = conn.execute("SELECT COUNT(*) FROM content_sources WHERE parent_id = ?", (parent["id"],)).fetchone()[0]
        if not access["can_upload"]:
            raise HTTPException(403, "Adding to the content library needs your agreement and the app owner's approval first.")
        if mine >= PARENT_UPLOAD_COUNT:
            raise HTTPException(409, f"That is the most that can be added ({PARENT_UPLOAD_COUNT} files).")
        original = clean_filename(file.filename)
        vals, errors = library_form_errors(kind, title or Path(original).stem, grade, subject, "", notes)
        paper, paper_errors = paper_details(exam_year, exam_name, school, total_marks, has_answer_key, via, capture_batch, page_no, make_layout)
        errors.update(paper_errors)
        if kind not in PARENT_KINDS:
            errors["kind"] = "Choose what kind of material this is."
        if vals["grade"] is None:
            errors.setdefault("grade", "Choose the grade this is for.")
        if vals["subject"] is None:
            errors.setdefault("subject", "Choose the subject.")
        if errors:
            raise HTTPException(422, {"message": "Please fix the highlighted fields.", "fields": errors})
        row = save_upload(
            request, file, limit=min(PARENT_UPLOAD_LIMIT, settings.max_upload_bytes), kind=kind, vals=vals, paper=paper,
            parent_id=parent["id"], consent_version=access["agreed_version"], reveal_duplicate=False,
        )
        return source_view(row)

    @app.post("/api/parent/library/zip", status_code=201)
    def library_parent_zip(
        request: Request,
        file: UploadFile = File(...),
        kind: str = Form(...),
        title: str = Form(""),
        grade: str = Form(""),
        subject: str = Form(""),
        notes: str = Form(""),
        exam_year: str = Form(""),
        exam_name: str = Form(""),
        school: str = Form(""),
        total_marks: str = Form(""),
        has_answer_key: str = Form(""),
        make_layout: str = Form(""),
        parent: sqlite3.Row = Depends(current_parent),
    ) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            access = access_view(conn, parent)
            mine = conn.execute("SELECT COUNT(*) FROM content_sources WHERE parent_id = ?", (parent["id"],)).fetchone()[0]
        if not access["can_upload"]:
            raise HTTPException(403, "Adding to the content library needs your agreement and the app owner's approval first.")
        if mine >= PARENT_UPLOAD_COUNT:
            raise HTTPException(409, f"That is the most that can be added ({PARENT_UPLOAD_COUNT} files).")
        vals, errors = library_form_errors(kind, "x", grade, subject, "", notes)
        paper, paper_errors = paper_details(exam_year, exam_name, school, total_marks, has_answer_key, "upload", "", "", make_layout)
        errors.update(paper_errors)
        if kind not in PARENT_KINDS:
            errors["kind"] = "Choose what kind of material this is."
        if vals["grade"] is None:
            errors.setdefault("grade", "Choose the grade this is for.")
        if vals["subject"] is None:
            errors.setdefault("subject", "Choose the subject.")
        if errors:
            raise HTTPException(422, {"message": "Please fix the highlighted fields.", "fields": errors})
        member_limit = min(PARENT_UPLOAD_LIMIT, settings.max_upload_bytes)
        return import_zip(request, file, zip_limit=member_limit * 4, member_limit=member_limit, room=PARENT_UPLOAD_COUNT - mine,
                          kind=kind, vals=vals, title=st.clean(title), paper=paper, parent_id=parent["id"],
                          consent_version=access["agreed_version"], reveal_duplicate=False)

    @app.delete("/api/parent/library/uploads/{source_id}", status_code=204)
    def library_parent_remove(source_id: int, parent: sqlite3.Row = Depends(current_parent)) -> None:
        with db.session(settings.db_path) as conn:
            r = conn.execute("SELECT * FROM content_sources WHERE id = ? AND parent_id = ?", (source_id, parent["id"])).fetchone()
            if r is None:
                raise HTTPException(404, "No such item")
            access = conn.execute("SELECT status FROM library_access WHERE parent_id = ?", (parent["id"],)).fetchone()
            if access is not None and access["status"] == "withdrawn":
                # what the parent agreed to: withdrawing consent does not take back what was already added
                raise HTTPException(409, "You withdrew your consent, so what you added can no longer be removed.")
            conn.execute("DELETE FROM content_sources WHERE id = ?", (source_id,))
        path = stored_path(r)
        if path is not None:
            path.unlink(missing_ok=True)
            path.with_name(f"{r['sha256']}.extracted.txt").unlink(missing_ok=True)

    # -- the owner decides who may share --

    @app.get("/api/admin/library/access")
    def library_access_list(_: sqlite3.Row = Depends(current_admin)) -> list[dict[str, Any]]:
        with db.session(settings.db_path) as conn:
            rows = conn.execute(
                "SELECT a.*, p.first_name, p.last_name, p.email,"
                " (SELECT COUNT(*) FROM students s WHERE s.parent_id = p.id) AS children,"
                " (SELECT COUNT(*) FROM content_sources c WHERE c.parent_id = p.id) AS uploads"
                " FROM library_access a JOIN parents p ON p.id = a.parent_id"
                " ORDER BY (a.status = 'requested') DESC, a.updated_at DESC").fetchall()
            out = []
            for r in rows:
                log = conn.execute(
                    "SELECT event, consent_version, note, at FROM library_access_log WHERE parent_id = ? ORDER BY id",
                    (r["parent_id"],)).fetchall()
                out.append({
                    "parent_id": r["parent_id"], "name": f"{r['first_name']} {r['last_name']}", "email": r["email"],
                    "children": r["children"], "uploads": r["uploads"], "status": r["status"],
                    "consent_version": r["consent_version"], "consent_current": r["consent_version"] == consent.VERSION,
                    "consent_text": r["consent_text"], "consented_at": r["consented_at"], "requested_at": r["requested_at"],
                    "decided_at": r["decided_at"], "owner_note": r["owner_note"],
                    "history": [dict(h) for h in log],
                })
            return out

    @app.post("/api/admin/library/access/{parent_id}")
    def library_access_decide(
        parent_id: int, body: AccessDecisionIn, admin: sqlite3.Row = Depends(current_admin)
    ) -> dict[str, Any]:
        allowed_from = {"approve": ("requested", "denied", "revoked"), "deny": ("requested",), "revoke": ("approved",)}
        new_status = {"approve": "approved", "deny": "denied", "revoke": "revoked"}[body.action]
        with db.session(settings.db_path) as conn:
            row = conn.execute("SELECT * FROM library_access WHERE parent_id = ?", (parent_id,)).fetchone()
            if row is None:
                raise HTTPException(404, "That parent hasn't asked to add to the library.")
            if row["status"] == "withdrawn":
                raise HTTPException(409, "That parent has withdrawn their consent, so there is nothing to decide.")
            if row["status"] not in allowed_from[body.action]:
                raise HTTPException(409, f"That can't be done when the status is “{row['status']}”.")
            note = body.note.strip() or None
            conn.execute(
                "UPDATE library_access SET status = ?, decided_at = ?, decided_by = ?, owner_note = ?, updated_at = ?"
                " WHERE parent_id = ?", (new_status, db.now(), admin["id"], note, db.now(), parent_id))
            log_access(conn, parent_id, {"approve": "approved", "deny": "denied", "revoke": "revoked"}[body.action],
                       version=row["consent_version"], admin_id=admin["id"], note=note)
        return {"parent_id": parent_id, "status": new_status}

    # ---- rewards ---------------------------------------------------------------------------------
    from . import feedback_routes
    feedback_routes.register(app, settings=settings, current_principal=current_principal, current_admin=current_admin)
    from . import rewards_routes

    rewards_routes.register(app, settings=settings, current_child=current_child, current_parent=current_parent,
                            child_of=child_of, today=today, notify_parent=notify_parent)

    # ---- the paper generator ---------------------------------------------------------------------
    from . import papers_routes

    papers_routes.register(app, settings=settings, state=state, current_parent=current_parent, child_of=child_of,
                           approved_ids=approved_ids, ai_client=ai or ClaudeClient(settings.ai),
                           current_child=current_child, notify_parent=notify_parent, now=lambda: app.state.now())

    from . import submissions_routes

    submissions_routes.register(app, settings=settings, state=state, current_parent=current_parent, current_child=current_child,
                                notify_parent=notify_parent, now=lambda: app.state.now(), today=today,
                                approved_ids=approved_ids, reward_checks=reward_checks)

    # ---- the owner's "Add to knowledge base" ---------------------------------------------------
    from . import knowledge_routes

    knowledge_routes.register(
        app, settings=settings, state=state, ai_client=ai or ClaudeClient(settings.ai),
        current_admin=current_admin, stored_path=stored_path,
    )

    # ---- Pages -------------------------------------------------------------------------------
    # The screens are the Next.js app built into desktop/ui/out (static files), served from "/".

    ui_ready = (settings.ui_dir / "index.html").is_file()
    if ui_ready:
        app.mount("/", StaticFiles(directory=settings.ui_dir, html=True), name="ui")
    else:
        @app.get("/", include_in_schema=False)
        def not_built() -> HTMLResponse:
            return HTMLResponse(NOT_BUILT_PAGE, status_code=503)

    return app
