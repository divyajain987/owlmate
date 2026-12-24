"""The FastAPI app: JSON API under /api, the pages from desktop/web at /."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
from urllib.parse import urlsplit
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import db
from . import students as st
from .config import Settings
from .grading import NotGradable, grade
from .mailer import MailError, Mailer, SmtpMailer
from .qbank import PENDING_REVIEW, SUBJECT_NAMES, QuestionBank, is_draft, load_bank, public_question

WEAK_BELOW = 0.6  # a sub-topic is "weak" when under 60% of its questions were last answered right


class NewRound(BaseModel):
    chapter_key: str | None = None
    kind: Literal["chapter", "retry_wrong"] = "chapter"
    from_round_id: int | None = None  # required for retry_wrong


class AnswerIn(BaseModel):
    question_id: str
    chosen: str = Field(min_length=1, max_length=1)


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


def create_app(settings: Settings | None = None, mailer: Mailer | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    db.migrate(settings.db_path)
    state: dict[str, QuestionBank] = {"bank": load_bank(settings.data_dir, settings.schema_path)}
    limiter = st.AttemptLimiter()
    mail: Mailer = mailer or SmtpMailer(settings.smtp)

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

    def approved_ids(conn: sqlite3.Connection) -> set[str]:
        return {qid for qid, status in review_state(conn)[0].items() if status == "approved"}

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
        items = []
        for qid in json.loads(row["question_ids"]):
            q = bank().questions.get(qid)
            if q is None:  # removed from the bank since this round was played
                continue
            a = answers.get(qid)
            items.append(
                {
                    **public_question(q),
                    "chosen": a["chosen"] if a else None,
                    "is_correct": bool(a["is_correct"]) if a else None,
                    "correct_answer": q["correct_answer"],
                    "explanation": q["explanation"],
                }
            )
        correct = sum(1 for i in items if i["is_correct"])
        ch = bank().chapter(row["chapter_key"])
        return {
            "round_id": row["id"],
            "chapter": ch.summary(approved_ids(conn)) if ch else {"key": row["chapter_key"], "title": row["chapter_key"]},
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
        state["bank"] = load_bank(settings.data_dir, settings.schema_path)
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
        out = [ch.summary(approved) for ch in bank().chapters.values() if ch.grade == student["grade"]]
        return [c for c in out if c["practice_count"] > 0]  # nothing to practise yet (e.g. all drafts): hidden

    @app.post("/api/rounds", status_code=201)
    def start_round(body: NewRound, student: sqlite3.Row = Depends(current_child)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            if body.kind == "retry_wrong":
                if body.from_round_id is None:
                    raise HTTPException(422, "from_round_id is needed to retry wrong answers")
                parent = get_round(conn, body.from_round_id, student)
                results = round_results(conn, parent)
                qids = [i["id"] for i in results["items"] if not i["is_correct"]]
                chapter_key = parent["chapter_key"]
                if not qids:
                    raise HTTPException(409, "Nothing to retry: every answer in that round was right")
            else:
                ch = bank().chapter(body.chapter_key or "")
                if ch is None:
                    raise HTTPException(404, "No such chapter")
                qids = [q["id"] for q in ch.live_questions(approved_ids(conn))]
                chapter_key = ch.key
                if not qids:
                    raise HTTPException(409, "This chapter has no MCQ or true/false questions yet")

            cur = conn.execute(
                "INSERT INTO rounds (chapter_key, kind, parent_round_id, question_ids, started_at,"
                " student_id) VALUES (?, ?, ?, ?, ?, ?)",
                (chapter_key, body.kind, body.from_round_id, json.dumps(qids), db.now(), student["id"]),
            )
            round_id = cur.lastrowid
        ch = bank().chapter(chapter_key)
        with db.session(settings.db_path) as conn:
            approved = approved_ids(conn)
        return {
            "round_id": round_id,
            "kind": body.kind,
            "chapter": ch.summary(approved) if ch else None,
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
        return {
            "is_correct": is_correct,
            "correct_answer": q["correct_answer"],
            "explanation": q["explanation"],
        }

    @app.post("/api/rounds/{round_id}/finish")
    def finish(round_id: int, student: sqlite3.Row = Depends(current_child)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            row = get_round(conn, round_id, student)
            if not row["finished_at"]:
                conn.execute("UPDATE rounds SET finished_at = ? WHERE id = ?", (db.now(), round_id))
                row = get_round(conn, round_id, student)
            return round_results(conn, row)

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

    def build_progress(student: sqlite3.Row) -> dict[str, Any]:
        """One student's progress. Used by the student's own page and by their parent's view."""
        sid = student["id"]
        with db.session(settings.db_path) as conn:
            rounds = conn.execute(
                "SELECT * FROM rounds WHERE student_id = ? AND finished_at IS NOT NULL"
                " ORDER BY finished_at, id",
                (sid,),
            ).fetchall()
            mine = "FROM answers a JOIN rounds r ON r.id = a.round_id WHERE r.student_id = ?"
            # Latest answer per question, across all of this student's rounds.
            latest = {
                r["question_id"]: bool(r["is_correct"])
                for r in conn.execute(
                    f"SELECT a.question_id, a.is_correct {mine} ORDER BY a.answered_at, a.rowid",
                    (sid,),
                )
            }
            days = conn.execute(
                f"SELECT COUNT(DISTINCT substr(a.answered_at, 1, 10)) {mine}", (sid,)
            ).fetchone()[0]
            total_answers = conn.execute(f"SELECT COUNT(*) {mine}", (sid,)).fetchone()[0]
            stamps = [r[0] for r in conn.execute(f"SELECT a.answered_at {mine}", (sid,))]
            approved = approved_ids(conn)
            by_chapter: dict[str, list[dict[str, Any]]] = defaultdict(list)
            history: list[dict[str, Any]] = []
            for r in rounds:
                res = round_results(conn, r)
                by_chapter[r["chapter_key"]].append(res)
                history.append({
                    "round_id": res["round_id"], "finished_at": res["finished_at"], "kind": res["kind"],
                    "chapter_key": r["chapter_key"], "chapter_title": res["chapter"].get("title"),
                    "correct": res["correct"], "total": res["total"], "percent": res["percent"],
                })

        out = []
        for ch in bank().chapters.values():
            played = by_chapter.get(ch.key, [])
            live = ch.live_questions(approved)
            if (ch.grade != student["grade"] or not live) and not played:
                continue
            full = [r for r in played if r["kind"] == "chapter"]
            topics: dict[str, list[bool]] = defaultdict(list)
            totals: dict[str, int] = defaultdict(int)
            for q in live:
                totals[q["sub_topic"]] += 1
                if q["id"] in latest:
                    topics[q["sub_topic"]].append(latest[q["id"]])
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
        return {
            "days_practised": days, "answers": total_answers, "chapters": out,
            "history": history[-60:],  # finished rounds, oldest first: the score-over-time chart
            "activity": daily_activity(stamps, 28),
        }

    @app.get("/api/progress")
    def progress(student: sqlite3.Row = Depends(current_child)) -> dict[str, Any]:
        return build_progress(student)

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
    def child_progress(child_id: int, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            child = child_of(conn, parent, child_id)
        return {"child": st.public_child(child), **build_progress(child)}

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
        return {
            "review": {"drafts": len(drafts), **counts, "approved_in_bulk": in_bulk},
            "library": {
                "total": sum(r["n"] for r in sources),
                "needs_ocr": sum(r["n"] for r in sources if r["status"] == "needs_ocr"),
                "by_kind": {k: sum(r["n"] for r in sources if r["kind"] == k) for k in LIBRARY_KINDS},
            },
        }

    @app.get("/api/admin/library")
    def library_list(_: sqlite3.Row = Depends(current_admin)) -> list[dict[str, Any]]:
        with db.session(settings.db_path) as conn:
            rows = conn.execute("SELECT * FROM content_sources ORDER BY id DESC").fetchall()
        return [source_view(r) for r in rows]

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
        admin: sqlite3.Row = Depends(current_admin),
    ) -> dict[str, Any]:
        limit = settings.max_upload_bytes
        declared = request.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > limit + 1_000_000:
            raise HTTPException(413, f"That file is too big (the limit is {limit // (1024 * 1024)} MB).")
        original = clean_filename(file.filename)
        vals, errors = library_form_errors(kind, title or Path(original).stem, grade, subject, chapter_no, notes)
        if kind not in LIBRARY_KINDS or kind == "link":
            errors["kind"] = "Choose what kind of material this is."
        if errors:
            raise HTTPException(422, {"message": "Please fix the highlighted fields.", "fields": errors})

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
                raise HTTPException(409, {
                    "message": f"That exact file is already in the library as “{dup['title']}”.",
                    "fields": {"file": "That file is already in the library."},
                })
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
                " mime, bytes, sha256, pages, text_chars, status, notes, admin_id, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (kind, vals["title"], vals["grade"], vals["subject"], vals["chapter_no"], original,
                 f"{digest[:2]}/{digest}.{ext}", mime, size, digest, pages, chars, status, vals["notes"],
                 admin["id"], db.now()),
            )
            row = conn.execute("SELECT * FROM content_sources WHERE id = ?", (cur.lastrowid,)).fetchone()
        return source_view(row)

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
