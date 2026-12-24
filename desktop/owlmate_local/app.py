"""The FastAPI app: JSON API under /api, the pages from desktop/web at /."""

from __future__ import annotations

import json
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
from .qbank import QuestionBank, load_bank, public_question

WEAK_BELOW = 0.6  # a sub-topic is "weak" when under 60% of its questions were last answered right


class NewRound(BaseModel):
    chapter_key: str | None = None
    kind: Literal["chapter", "retry_wrong"] = "chapter"
    from_round_id: int | None = None  # required for retry_wrong


class AnswerIn(BaseModel):
    question_id: str
    chosen: str = Field(min_length=1, max_length=1)


class SignIn(BaseModel):
    student_id: int
    pin: str = Field(max_length=10)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    db.migrate(settings.db_path)
    state: dict[str, QuestionBank] = {"bank": load_bank(settings.data_dir, settings.schema_path)}
    limiter = st.PinLimiter()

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
                " WHERE x.token_hash = ?",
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
        }

    @app.post("/api/reload")
    def reload_bank() -> dict[str, Any]:
        """Re-read data/ after adding or editing chapter files, without restarting."""
        state["bank"] = load_bank(settings.data_dir, settings.schema_path)
        return health()

    # ---- API: students and sign-in -----------------------------------------------------------

    @app.get("/api/students")
    def list_students() -> list[dict[str, Any]]:
        """For the "Who's practising?" screen: names and grade only."""
        with db.session(settings.db_path) as conn:
            rows = conn.execute(
                "SELECT id, first_name, last_name, grade, section FROM students"
                " ORDER BY first_name, last_name"
            ).fetchall()
        return [dict(r) for r in rows]

    @app.post("/api/students", status_code=201)
    def register(body: dict[str, Any], response: Response) -> dict[str, Any]:
        values, errors = st.validate_registration(body)
        if errors:
            raise HTTPException(422, {"message": "Please fix the highlighted fields.", "fields": errors})
        with db.session(settings.db_path) as conn:
            first = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0
            cur = conn.execute(
                "INSERT INTO students (first_name, last_name, school, board, grade, section,"
                " date_of_birth, parent_email, pin_hash, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    values["first_name"], values["last_name"], values["school"], values["board"],
                    values["grade"], values["section"], values["date_of_birth"],
                    values["parent_email"], st.hash_pin(values["pin"]), db.now(),
                ),
            )
            student_id = cur.lastrowid
            if first:  # rounds played before students existed belong to the first student
                conn.execute("UPDATE rounds SET student_id = ? WHERE student_id IS NULL", (student_id,))
            start_session(conn, response, student_id)
            row = conn.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
        return st.public_profile(row)

    @app.post("/api/session")
    def sign_in(body: SignIn, response: Response) -> dict[str, Any]:
        wait = limiter.wait_seconds(body.student_id)
        if wait:
            raise HTTPException(429, f"Too many wrong PINs. Try again in {wait} seconds.")
        with db.session(settings.db_path) as conn:
            row = conn.execute("SELECT * FROM students WHERE id = ?", (body.student_id,)).fetchone()
            if row is None or not st.check_pin(body.pin, row["pin_hash"]):
                if row is not None:
                    limiter.failed(body.student_id)
                raise HTTPException(401, "That PIN isn't right.")
            limiter.succeeded(body.student_id)
            start_session(conn, response, row["id"])
        return st.public_profile(row)

    @app.delete("/api/session", status_code=204)
    def sign_out(request: Request, response: Response) -> None:
        token = request.cookies.get(st.SESSION_COOKIE)
        if token:
            with db.session(settings.db_path) as conn:
                conn.execute("DELETE FROM sessions WHERE token_hash = ?", (st.token_hash(token),))
        response.delete_cookie(st.SESSION_COOKIE, path="/")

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
