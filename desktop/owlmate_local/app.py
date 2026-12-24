"""The FastAPI app: JSON API under /api, the pages from desktop/web at /."""

from __future__ import annotations

import json
import secrets
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import db
from . import students as st
from .config import Settings
from .grading import NotGradable, grade
from .mailer import MailError, Mailer, SmtpMailer
from .qbank import QuestionBank, load_bank, public_question

WEAK_BELOW = 0.6  # a sub-topic is "weak" when under 60% of its questions were last answered right


class NewRound(BaseModel):
    chapter_key: str | None = None
    kind: Literal["chapter", "retry_wrong"] = "chapter"
    from_round_id: int | None = None  # required for retry_wrong


class AnswerIn(BaseModel):
    question_id: str
    chosen: str = Field(min_length=1, max_length=1)


class Credentials(BaseModel):
    email: str = Field(max_length=254)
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


BAD_CODE = "That code isn't right or has expired. Ask for a new one."
NO_MAIL = "Email isn't set up yet, so codes can't be sent. See desktop/README.md, 'Email setup'."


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
        return response

    def bank() -> QuestionBank:
        return state["bank"]

    # ---- who is signed in --------------------------------------------------------------------

    def start_session(conn: sqlite3.Connection, response: Response, student_id: int) -> None:
        token, hashed = st.new_session_token()
        conn.execute(
            "INSERT INTO sessions (token_hash, student_id, created_at) VALUES (?, ?, ?)",
            (hashed, student_id, db.now()),
        )
        response.set_cookie(
            st.SESSION_COOKIE, token, httponly=True, samesite="strict", path="/",
            max_age=st.SESSION_HOURS * 3600,
        )

    def current_student(request: Request) -> sqlite3.Row:
        token = request.cookies.get(st.SESSION_COOKIE)
        if not token:
            raise HTTPException(401, "Please choose who is practising")
        oldest = (datetime.now(timezone.utc) - timedelta(hours=st.SESSION_HOURS)).isoformat(
            timespec="seconds"
        )
        with db.session(settings.db_path) as conn:
            conn.execute("DELETE FROM sessions WHERE created_at < ?", (oldest,))
            row = conn.execute(
                "SELECT s.* FROM sessions x JOIN students s ON s.id = x.student_id"
                " WHERE x.token_hash = ? AND s.email_verified_at IS NOT NULL",
                (st.token_hash(token),),
            ).fetchone()
        if row is None:
            raise HTTPException(401, "Please choose who is practising")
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
            "chapter": ch.summary() if ch else {"key": row["chapter_key"], "title": row["chapter_key"]},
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

    # ---- API: registration, email codes, login ----------------------------------------------

    def student_by_email(conn: sqlite3.Connection, email: str) -> sqlite3.Row | None:
        return conn.execute("SELECT * FROM students WHERE email = ?", (email,)).fetchone()

    def issue_code(conn: sqlite3.Connection, student_id: int, purpose: str) -> str:
        """Make a new code, replacing any earlier unused one. Returns the code to email."""
        code, salt = st.new_code(), secrets.token_hex(8)
        stamp = db.now()
        conn.execute(
            "UPDATE email_codes SET used_at = ? WHERE student_id = ? AND purpose = ? AND used_at IS NULL",
            (stamp, student_id, purpose),
        )
        conn.execute(
            "INSERT INTO email_codes (student_id, purpose, salt, code_hash, created_at, expires_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (student_id, purpose, salt, st.hash_code(code, salt), stamp, st.code_expiry()),
        )
        return code

    def resend_wait(conn: sqlite3.Connection, student_id: int, purpose: str) -> int:
        """Seconds until another code may be sent (0 = now)."""
        row = conn.execute(
            "SELECT created_at FROM email_codes WHERE student_id = ? AND purpose = ?"
            " ORDER BY id DESC LIMIT 1",
            (student_id, purpose),
        ).fetchone()
        if row is None:
            return 0
        age = st.seconds_since(row["created_at"])
        return int(st.RESEND_SECONDS - age) + 1 if age < st.RESEND_SECONDS else 0

    def redeem_code(conn: sqlite3.Connection, student_id: int, purpose: str, code: str) -> str | None:
        """Check a typed code. Returns an error message, or None when it was right (and is now used).
        Wrong guesses are counted and committed, so the caller must raise only after the
        transaction ends."""
        row = conn.execute(
            "SELECT * FROM email_codes WHERE student_id = ? AND purpose = ? AND used_at IS NULL"
            " ORDER BY id DESC LIMIT 1",
            (student_id, purpose),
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

    @app.post("/api/students", status_code=201)
    def register(body: dict[str, Any]) -> dict[str, Any]:
        """Create the account (not yet usable) and email a code to confirm the address."""
        require_mail()
        values, errors = st.validate_registration(body)
        if errors:
            raise HTTPException(422, {"message": "Please fix the highlighted fields.", "fields": errors})
        code: str | None = None
        with db.session(settings.db_path) as conn:
            existing = student_by_email(conn, values["email"])
            if existing is not None and existing["email_verified_at"]:
                raise HTTPException(409, {
                    "message": "That email is already registered.",
                    "fields": {"email": "That email is already registered. Please log in instead."},
                })
            columns = (
                values["first_name"], values["last_name"], values["school"], values["board"],
                values["grade"], values["section"], values["date_of_birth"], values["parent_email"],
                st.hash_password(values["password"]),
            )
            if existing is None:
                cur = conn.execute(
                    "INSERT INTO students (first_name, last_name, school, board, grade, section,"
                    " date_of_birth, parent_email, password_hash, email, created_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (*columns, values["email"], db.now()),
                )
                student_id = cur.lastrowid
            else:  # an earlier, never-confirmed attempt with this email: replace its details
                student_id = existing["id"]
                conn.execute(
                    "UPDATE students SET first_name = ?, last_name = ?, school = ?, board = ?, grade = ?,"
                    " section = ?, date_of_birth = ?, parent_email = ?, password_hash = ? WHERE id = ?",
                    (*columns, student_id),
                )
            if resend_wait(conn, student_id, "verify") == 0:
                code = issue_code(conn, student_id, "verify")
        if code:
            send_code(values["email"], values["first_name"], "verify", code)
        return {"pending_verification": True, "email": values["email"]}

    @app.post("/api/verify")
    def verify(body: VerifyIn, response: Response) -> dict[str, Any]:
        """Confirm the email with the emailed code, and log in."""
        email = st.normalise_email(body.email)
        error: str | None = BAD_CODE
        profile = None
        with db.session(settings.db_path) as conn:
            row = student_by_email(conn, email)
            if row is not None and not row["email_verified_at"]:
                error = redeem_code(conn, row["id"], "verify", body.code)
                if error is None:
                    first = conn.execute(
                        "SELECT COUNT(*) FROM students WHERE email_verified_at IS NOT NULL"
                    ).fetchone()[0] == 0
                    conn.execute(
                        "UPDATE students SET email_verified_at = ? WHERE id = ?", (db.now(), row["id"])
                    )
                    if first:  # rounds played before students existed belong to the first student
                        conn.execute(
                            "UPDATE rounds SET student_id = ? WHERE student_id IS NULL", (row["id"],)
                        )
                    start_session(conn, response, row["id"])
                    profile = st.public_profile(student_by_email(conn, email))
        if error:
            raise HTTPException(400, error)
        return profile

    @app.post("/api/verify/resend")
    def resend_verification(body: EmailOnly) -> dict[str, Any]:
        require_mail()
        email = st.normalise_email(body.email)
        code = None
        with db.session(settings.db_path) as conn:
            row = student_by_email(conn, email)
            if row is not None and not row["email_verified_at"]:
                wait = resend_wait(conn, row["id"], "verify")
                if wait:
                    raise HTTPException(429, f"Please wait {wait} seconds before asking for another code.")
                code = issue_code(conn, row["id"], "verify")
        if code:
            send_code(email, row["first_name"], "verify", code)
        return {"ok": True}  # the same answer whether or not the email is registered

    @app.post("/api/session")
    def log_in(body: Credentials, response: Response) -> dict[str, Any]:
        email = st.normalise_email(body.email)
        wait = limiter.wait_seconds(email)
        if wait:
            raise HTTPException(429, f"Too many wrong tries. Try again in {wait} seconds.")
        code = None
        with db.session(settings.db_path) as conn:
            row = student_by_email(conn, email)
            right = st.check_password(body.password, row["password_hash"] if row else st.DUMMY_HASH)
            if row is None or not right:
                limiter.failed(email)
                raise HTTPException(401, "That email or password isn't right.")
            limiter.succeeded(email)
            if not row["email_verified_at"]:
                if mail.configured and resend_wait(conn, row["id"], "verify") == 0:
                    code = issue_code(conn, row["id"], "verify")
            else:
                start_session(conn, response, row["id"])
                return st.public_profile(row)
        if code:
            send_code(email, row["first_name"], "verify", code)
        raise HTTPException(403, {
            "message": "Please confirm your email first. We've sent a code to " + email + ".",
            "code": "unverified",
            "email": email,
        })

    @app.delete("/api/session", status_code=204)
    def log_out(request: Request, response: Response) -> None:
        token = request.cookies.get(st.SESSION_COOKIE)
        if token:
            with db.session(settings.db_path) as conn:
                conn.execute("DELETE FROM sessions WHERE token_hash = ?", (st.token_hash(token),))
        response.delete_cookie(st.SESSION_COOKIE, path="/")

    @app.post("/api/password/forgot")
    def forgot_password(body: EmailOnly) -> dict[str, Any]:
        require_mail()
        email = st.normalise_email(body.email)
        code = None
        with db.session(settings.db_path) as conn:
            row = student_by_email(conn, email)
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
            row = student_by_email(conn, email)
            if row is not None and row["email_verified_at"]:
                error = redeem_code(conn, row["id"], "reset", body.code)
                if error is None:
                    conn.execute(
                        "UPDATE students SET password_hash = ? WHERE id = ?",
                        (st.hash_password(body.password), row["id"]),
                    )
                    conn.execute("DELETE FROM sessions WHERE student_id = ?", (row["id"],))
                    limiter.succeeded(email)
        if error:
            raise HTTPException(400, error)
        return {"ok": True}

    @app.get("/api/me")
    def me(student: sqlite3.Row = Depends(current_student)) -> dict[str, Any]:
        return st.public_profile(student)

    # ---- API: practice (signed in) -----------------------------------------------------------

    @app.get("/api/chapters")
    def chapters(student: sqlite3.Row = Depends(current_student)) -> list[dict[str, Any]]:
        return [ch.summary() for ch in bank().chapters.values() if ch.grade == student["grade"]]

    @app.post("/api/rounds", status_code=201)
    def start_round(body: NewRound, student: sqlite3.Row = Depends(current_student)) -> dict[str, Any]:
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
                qids = [q["id"] for q in ch.practice_questions]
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
        return {
            "round_id": round_id,
            "kind": body.kind,
            "chapter": ch.summary() if ch else None,
            "questions": [public_question(bank().questions[q]) for q in qids],
        }

    @app.post("/api/rounds/{round_id}/answers")
    def answer(
        round_id: int, body: AnswerIn, student: sqlite3.Row = Depends(current_student)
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
    def finish(round_id: int, student: sqlite3.Row = Depends(current_student)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            row = get_round(conn, round_id, student)
            if not row["finished_at"]:
                conn.execute("UPDATE rounds SET finished_at = ? WHERE id = ?", (db.now(), round_id))
                row = get_round(conn, round_id, student)
            return round_results(conn, row)

    @app.get("/api/rounds/{round_id}")
    def results(round_id: int, student: sqlite3.Row = Depends(current_student)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            return round_results(conn, get_round(conn, round_id, student))

    @app.get("/api/progress")
    def progress(student: sqlite3.Row = Depends(current_student)) -> dict[str, Any]:
        sid = student["id"]
        with db.session(settings.db_path) as conn:
            rounds = conn.execute(
                "SELECT * FROM rounds WHERE student_id = ? AND finished_at IS NOT NULL"
                " ORDER BY finished_at",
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
            by_chapter: dict[str, list[dict[str, Any]]] = defaultdict(list)
            for r in rounds:
                by_chapter[r["chapter_key"]].append(round_results(conn, r))

        out = []
        for ch in bank().chapters.values():
            played = by_chapter.get(ch.key, [])
            if ch.grade != student["grade"] and not played:
                continue
            full = [r for r in played if r["kind"] == "chapter"]
            topics: dict[str, list[bool]] = defaultdict(list)
            for q in ch.practice_questions:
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
                    **ch.summary(),
                    "rounds": len(played),
                    "best_percent": max((r["percent"] for r in full), default=None),
                    "latest_percent": full[-1]["percent"] if full else None,
                    "latest_round_id": played[-1]["round_id"] if played else None,
                    "mastered": sum(1 for q in ch.practice_questions if latest.get(q["id"])),
                    "seen": sum(1 for q in ch.practice_questions if q["id"] in latest),
                    "weak_sub_topics": weak,
                }
            )
        return {"days_practised": days, "answers": total_answers, "chapters": out}

    # ---- API: backups (signed in; a backup holds every student on this Mac) -------------------

    @app.get("/api/backups")
    def list_backups(_: sqlite3.Row = Depends(current_student)) -> list[dict[str, Any]]:
        if not settings.backup_dir.exists():
            return []
        files = sorted(settings.backup_dir.glob("owlmate-*.db"), reverse=True)
        return [{"name": f.name, "bytes": f.stat().st_size} for f in files]

    @app.post("/api/backups", status_code=201)
    def make_backup(_: sqlite3.Row = Depends(current_student)) -> dict[str, Any]:
        path = db.backup(settings.db_path, settings.backup_dir)
        return {"name": path.name, "bytes": path.stat().st_size, "folder": str(settings.backup_dir)}

    @app.get("/api/backups/{name}")
    def download_backup(name: str, _: sqlite3.Row = Depends(current_student)) -> FileResponse:
        path = settings.backup_dir / name
        if Path(name).name != name or not name.startswith("owlmate-") or not path.is_file():
            raise HTTPException(404, "No such backup")
        return FileResponse(path, media_type="application/x-sqlite3", filename=name)

    # ---- Pages -------------------------------------------------------------------------------

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(settings.web_dir / "index.html")

    app.mount("/static", StaticFiles(directory=settings.web_dir), name="static")
    return app
