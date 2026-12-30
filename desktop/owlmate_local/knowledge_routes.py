"""The owner's "Add to knowledge base" flow: start a reading job for an uploaded file, watch it, review the
questions it found, and approve the good ones into the question bank. Nothing found is used until approved."""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import traceback
from datetime import date
from pathlib import Path
from typing import Any, Callable

from fastapi import Depends, FastAPI, HTTPException
from jsonschema import Draft7Validator
from pydantic import BaseModel, Field

from . import consent, db, knowledge, paper_template
from .ai import AiClient, AiError
from .config import Settings
from .qbank import BOARDS, DEFAULT_BOARD, SUBJECT_NAMES, QuestionBank, chapter_key, load_bank

log = logging.getLogger("owlmate.knowledge")
ACTIVE = ("queued", "running")


class IngestIn(BaseModel):
    grade: int | None = Field(default=None, ge=1, le=12)
    subject: str | None = Field(default=None, max_length=30)
    board: str | None = Field(default=None, max_length=10)  # CBSE, ICSE, STATE or OTHER; left out means CBSE
    mode: str | None = Field(default=None, max_length=10)
    page_from: int | None = Field(default=None, ge=1, le=5000)
    page_to: int | None = Field(default=None, ge=1, le=5000)
    send_to_ai: bool = False  # the owner's explicit yes to sending the pages to Anthropic


class OptionIn(BaseModel):
    key: str = Field(max_length=1)
    text: str = Field(max_length=500)


class CandidateEdit(BaseModel):
    qtype: str | None = Field(default=None, max_length=20)
    stem: str | None = Field(default=None, max_length=4000)
    options: list[OptionIn] | None = Field(default=None, max_length=6)
    answer: str | None = Field(default=None, max_length=2000)
    explanation: str | None = Field(default=None, max_length=2000)
    marks: float | None = Field(default=None, ge=0, le=100)
    difficulty: str | None = Field(default=None, max_length=10)
    bloom_level: str | None = Field(default=None, max_length=10)
    chapter_no: int | None = Field(default=None, ge=1, le=200)
    sub_topic: str | None = Field(default=None, max_length=120)


def register(
    app: FastAPI, *, settings: Settings, state: dict[str, QuestionBank], ai_client: AiClient,
    current_admin: Callable[..., sqlite3.Row], stored_path: Callable[[sqlite3.Row], Path | None],
) -> None:
    run_lock = threading.Lock()       # one reading job at a time
    file_lock = threading.Lock()      # one writer of the knowledge files at a time
    threads: list[threading.Thread] = []
    validator = Draft7Validator(json.loads(settings.schema_path.read_text(encoding="utf-8")))

    def bank() -> QuestionBank:
        return state["bank"]

    def reload() -> None:
        state["bank"] = load_bank(settings.data_dir, settings.schema_path, settings.kb_dir)

    def chapters_of(grade: int, subject: str) -> list[tuple[int, str]]:
        return [(c.chapter_no, c.title) for c in bank().chapters.values() if c.grade == grade and c.subject == subject]

    # A restart can't resume a job: say so instead of leaving it "running" forever.
    with db.session(settings.db_path) as conn:
        conn.execute("UPDATE ingest_jobs SET status = 'failed', error = ?, finished_at = ? WHERE status IN ('queued', 'running')",
                     ("The app was restarted while this was being read. Press the button again.", db.now()))

    # ---- views ------------------------------------------------------------------------------------

    def counts(conn: sqlite3.Connection, job_id: int) -> dict[str, int]:
        rows = conn.execute("SELECT status, COUNT(*) AS n FROM kb_candidates WHERE job_id = ? GROUP BY status", (job_id,)).fetchall()
        out = {"pending": 0, "approved": 0, "rejected": 0}
        out.update({r["status"]: r["n"] for r in rows})
        return out

    def job_view(conn: sqlite3.Connection, j: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": j["id"], "source_id": j["source_id"], "source_ids": json.loads(j["source_ids"]), "mode": j["mode"],
            "status": j["status"], "step": j["step"], "grade": j["grade"], "subject": j["subject"],
            "board": j["board"] or DEFAULT_BOARD,
            "pages_sent": j["pages_sent"], "model": j["model"], "prompt_version": j["prompt_version"],
            "input_tokens": j["input_tokens"], "output_tokens": j["output_tokens"], "found": j["found"],
            "error": j["error"], "profile": json.loads(j["profile"]) if j["profile"] else None,
            "created_at": j["created_at"], "finished_at": j["finished_at"], "counts": counts(conn, j["id"]),
        }

    def candidate_view(c: sqlite3.Row, grade: int, subject: str, board: str | None = None) -> dict[str, Any]:
        item = {
            "id": c["id"], "job_id": c["job_id"], "source_id": c["source_id"], "status": c["status"], "number": c["number"],
            "page": c["page"], "qtype": c["qtype"], "stem": c["stem"], "options": json.loads(c["options"] or "[]"),
            "answer": c["answer"], "rubric": json.loads(c["rubric"] or "[]"), "answer_from_paper": bool(c["answer_from_paper"]),
            "explanation": c["explanation"] or "", "marks": c["marks"], "difficulty": c["difficulty"],
            "difficulty_reason": c["difficulty_reason"] or "", "bloom_level": c["bloom_level"], "chapter_no": c["chapter_no"],
            "sub_topic": c["sub_topic"] or "", "needs_figure": bool(c["needs_figure"]), "confidence": c["confidence"],
            "edited": bool(c["edited"]), "question_id": c["question_id"],
        }
        ch = bank().chapters.get(chapter_key(grade, subject, c["chapter_no"])) if c["chapter_no"] else None
        q, problem = knowledge.candidate_to_question(
            item, grade=grade, subject=subject, chapter_title=ch.title if ch else f"Chapter {c['chapter_no']}",
            source_id=c["source_id"], validator=validator, board=board or DEFAULT_BOARD)
        item["problem"] = problem if q is None else None
        return item

    def latest_jobs(conn: sqlite3.Connection) -> dict[int, sqlite3.Row]:
        """The newest job covering each source (a job covers every page of one paper)."""
        out: dict[int, sqlite3.Row] = {}
        for j in conn.execute("SELECT * FROM ingest_jobs ORDER BY id").fetchall():
            for sid in json.loads(j["source_ids"]):
                out[sid] = j
        return out

    app.state.kb_status = lambda conn: {sid: job_view(conn, j) for sid, j in latest_jobs(conn).items()}

    # ---- starting a job ---------------------------------------------------------------------------

    def parent_gate(conn: sqlite3.Connection, rows: list[sqlite3.Row]) -> None:
        """A parent's file may only be sent to the AI if that parent agreed to exactly that, and still allows it."""
        for pid in {r["parent_id"] for r in rows if r["parent_id"]}:
            a = conn.execute("SELECT status, consent_version FROM library_access WHERE parent_id = ?", (pid,)).fetchone()
            if a is None or a["status"] != "approved":
                raise HTTPException(409, "The parent who added this has withdrawn or lost their permission, so it can't be sent to the AI.")
            if a["consent_version"] != consent.VERSION:
                raise HTTPException(409, {"message": "The parent who added this agreed before reading by AI was part of the agreement. "
                                                     "Nothing was sent. They need to agree again on their Content library page.",
                                          "code": "parent_consent_old"})

    @app.get("/api/admin/ai/status")
    def ai_status(_: sqlite3.Row = Depends(current_admin)) -> dict[str, Any]:
        return {"configured": ai_client.configured, "model": ai_client.model if ai_client.configured else None,
                "max_pages": settings.ai.max_pages}

    @app.post("/api/admin/library/{source_id}/ingest", status_code=202)
    def start_ingest(source_id: int, body: IngestIn, admin: sqlite3.Row = Depends(current_admin)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            src = conn.execute("SELECT * FROM content_sources WHERE id = ?", (source_id,)).fetchone()
            if src is None:
                raise HTTPException(404, "No such item")
            if src["kind"] == "link" or not src["stored_as"]:
                raise HTTPException(422, "Links can't be read. Download the page as a PDF and add that instead.")
            if not body.send_to_ai:
                raise HTTPException(422, {"message": "Please confirm that the pages may be sent to the AI.", "fields": {"send_to_ai": "Tick the box to confirm."}})
            if not ai_client.configured:
                raise HTTPException(409, {"message": "The Claude API key isn't set yet. Add OWLMATE_ANTHROPIC_KEY to desktop/config.env and restart the app.", "code": "ai_not_configured"})
            grade = body.grade or src["grade"]
            subject = body.subject or src["subject"]
            fields: dict[str, str] = {}
            if grade is None:
                fields["grade"] = "Choose the grade."
            if subject not in SUBJECT_NAMES:
                fields["subject"] = "Choose the subject."
            board = (body.board or DEFAULT_BOARD).upper()
            if board not in BOARDS:
                fields["board"] = "Choose CBSE, ICSE, State board or Other."
            mode = body.mode or ("extract" if src["kind"] in ("question_paper", "worksheet") else "material")
            if mode not in ("extract", "material"):
                fields["mode"] = "Choose what to do."
            if fields:
                raise HTTPException(422, {"message": "Please fix the highlighted fields.", "fields": fields})
            group = [src]
            if src["capture_batch"]:
                group = conn.execute(
                    "SELECT * FROM content_sources WHERE capture_batch = ? AND COALESCE(parent_id, 0) = COALESCE(?, 0)"
                    " ORDER BY page_no, id", (src["capture_batch"], src["parent_id"])).fetchall()
            ids = [r["id"] for r in group]
            if (body.page_from or body.page_to) and (len(group) != 1 or src["mime"] != "application/pdf"):
                raise HTTPException(422, {"message": "A page range works only for one PDF.", "fields": {"page_from": "Only for a single PDF."}})
            if body.page_from and body.page_to and body.page_from > body.page_to:
                raise HTTPException(422, {"message": "The first page must come before the last.", "fields": {"page_from": "Before the last page."}})
            marks = ",".join("?" * len(ids))
            for j in conn.execute(f"SELECT source_ids FROM ingest_jobs WHERE status IN ('queued', 'running')").fetchall():
                if set(json.loads(j["source_ids"])) & set(ids):
                    raise HTTPException(409, "That is already being read.")
            parent_gate(conn, group)
            conn.execute(f"UPDATE content_sources SET grade = COALESCE(grade, ?), subject = COALESCE(subject, ?) WHERE id IN ({marks})", (grade, subject, *ids))
            cur = conn.execute(
                "INSERT INTO ingest_jobs (source_id, source_ids, admin_id, mode, status, step, grade, subject, board, page_from, page_to,"
                " model, prompt_version, created_at) VALUES (?, ?, ?, ?, 'queued', 'Waiting to start', ?, ?, ?, ?, ?, ?, ?, ?)",
                (source_id, json.dumps(ids), admin["id"], mode, grade, subject, board, body.page_from, body.page_to, ai_client.model,
                 knowledge.EXTRACT_VERSION if mode == "extract" else knowledge.MATERIAL_VERSION, db.now()))
            job_id = cur.lastrowid
        t = threading.Thread(target=run_job, args=(job_id,), daemon=True)
        threads.append(t)
        t.start()
        with db.session(settings.db_path) as conn:
            return job_view(conn, conn.execute("SELECT * FROM ingest_jobs WHERE id = ?", (job_id,)).fetchone())

    def step(job_id: int, text: str, **cols: Any) -> None:
        sets = ", ".join(f"{k} = ?" for k in cols)
        with db.session(settings.db_path) as conn:
            conn.execute(f"UPDATE ingest_jobs SET step = ?{', ' + sets if sets else ''} WHERE id = ?", (text, *cols.values(), job_id))

    def fail(job_id: int, message: str) -> None:
        with db.session(settings.db_path) as conn:
            conn.execute("UPDATE ingest_jobs SET status = 'failed', step = NULL, error = ?, finished_at = ? WHERE id = ?", (message, db.now(), job_id))

    def run_job(job_id: int) -> None:
        with run_lock:
            try:
                with db.session(settings.db_path) as conn:
                    conn.execute("UPDATE ingest_jobs SET status = 'running', step = 'Preparing the pages', started_at = ? WHERE id = ?", (db.now(), job_id))
                    job = conn.execute("SELECT * FROM ingest_jobs WHERE id = ?", (job_id,)).fetchone()
                    ids = json.loads(job["source_ids"])
                    rows = [conn.execute("SELECT * FROM content_sources WHERE id = ?", (i,)).fetchone() for i in ids]
                if any(r is None for r in rows):
                    return fail(job_id, "That file was removed before it could be read.")
                files = []
                for r in rows:
                    path = stored_path(r)
                    if path is None or not path.is_file():
                        return fail(job_id, "The stored file is missing from the library folder.")
                    files.append({"path": path, "ext": path.suffix.lstrip("."), "title": r["title"]})
                blocks, pages = knowledge.build_blocks(files, job["page_from"], job["page_to"], settings.ai.max_pages)
                step(job_id, f"Reading {pages} page{'s' if pages != 1 else ''} with Claude. This can take a minute or two", pages_sent=pages)
                chapters = chapters_of(job["grade"], job["subject"])
                raw, usage = knowledge.extract(ai_client, blocks, mode=job["mode"], grade=job["grade"],
                                               subject_name=SUBJECT_NAMES[job["subject"]], chapters=chapters,
                                               board=job["board"] or DEFAULT_BOARD)
                step(job_id, "Sorting what was found")
                profile, found = knowledge.clean_result(raw, {no for no, _ in chapters})
                with db.session(settings.db_path) as conn:
                    for c in found:
                        conn.execute(
                            "INSERT INTO kb_candidates (job_id, source_id, number, page, qtype, stem, options, answer, rubric,"
                            " answer_from_paper, explanation, marks, difficulty, difficulty_reason, bloom_level, chapter_no,"
                            " sub_topic, needs_figure, confidence) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (job_id, job["source_id"], c["number"], c["page"], c["qtype"], c["stem"], json.dumps(c["options"]),
                             c["answer"], json.dumps(c["rubric"]), int(c["answer_from_paper"]), c["explanation"], c["marks"],
                             c["difficulty"], c["difficulty_reason"], c["bloom_level"], c["chapter_no"], c["sub_topic"],
                             int(c["needs_figure"]), c["confidence"]))
                    if conn.execute("SELECT 1 FROM content_sources WHERE id = ? AND make_layout = 1 AND layout IS NULL", (job["source_id"],)).fetchone():
                        read_layout = paper_template.from_ai(profile, found)  # keep the paper's layout for practice tests
                        if read_layout:
                            conn.execute("UPDATE content_sources SET layout = ? WHERE id = ?", (json.dumps(read_layout), job["source_id"]))
                    conn.execute(
                        "UPDATE ingest_jobs SET status = 'done', step = NULL, found = ?, profile = ?, input_tokens = ?,"
                        " output_tokens = ?, finished_at = ? WHERE id = ?",
                        (len(found), json.dumps(profile), usage["input_tokens"], usage["output_tokens"], db.now(), job_id))
            except AiError as exc:
                fail(job_id, str(exc))
            except Exception:  # noqa: BLE001 - a job must always end, whatever went wrong
                log.error("reading job %s failed:\n%s", job_id, traceback.format_exc())
                fail(job_id, "Something went wrong while reading. Try again, and if it keeps happening, check the app's terminal.")

    # ---- reading uploads automatically ------------------------------------------------------------
    # A question paper or worksheet added by the owner, or by a parent who agreed to it, is read without the
    # button: the questions are filed by grade, board, subject, chapter, type and difficulty and wait on the
    # owner's Knowledge base page. Only after the owner approves them do they reach every student.

    def board_for(conn: sqlite3.Connection, src: sqlite3.Row) -> str:
        """The board of the parent's children in that grade, when it is one board; otherwise CBSE."""
        if src["parent_id"] and src["grade"]:
            boards = {r["board"] for r in conn.execute(
                "SELECT board FROM students WHERE parent_id = ? AND grade = ?", (src["parent_id"], src["grade"]))}
            if len(boards) == 1 and next(iter(boards)) in BOARDS:
                return next(iter(boards))
        return DEFAULT_BOARD

    def auto_sweep() -> int:
        """Start a reading job for each new paper that is ready. Returns how many were started."""
        if not (settings.ai.auto_read and ai_client.configured):
            return 0
        started: list[int] = []
        with db.session(settings.db_path) as conn:
            covered: set[int] = set()
            for j in conn.execute("SELECT source_ids FROM ingest_jobs").fetchall():
                covered |= set(json.loads(j["source_ids"]))
            rows = conn.execute(
                "SELECT * FROM content_sources WHERE kind IN ('question_paper', 'worksheet') AND stored_as IS NOT NULL"
                " AND grade IS NOT NULL AND subject IS NOT NULL ORDER BY id").fetchall()
            now = db.now()
            seen: set[int] = set()
            for src in rows:
                if src["id"] in covered or src["id"] in seen:
                    continue
                group = [src]
                if src["capture_batch"]:
                    group = conn.execute(
                        "SELECT * FROM content_sources WHERE capture_batch = ? AND COALESCE(parent_id, 0) = COALESCE(?, 0)"
                        " ORDER BY page_no, id", (src["capture_batch"], src["parent_id"])).fetchall()
                ids = [r["id"] for r in group]
                seen |= set(ids)
                if any(i in covered for i in ids):
                    continue
                # wait until the newest page is old enough: more pages of the same paper may still be arriving
                if db.seconds_between(max(r["created_at"] for r in group), now) < settings.ai.auto_read_delay:
                    continue
                try:
                    parent_gate(conn, group)  # a parent's file only if they agreed to AI reading and still allow it
                except HTTPException:
                    continue
                cur = conn.execute(
                    "INSERT INTO ingest_jobs (source_id, source_ids, admin_id, mode, status, step, grade, subject, board,"
                    " model, prompt_version, created_at) VALUES (?, ?, NULL, 'extract', 'queued', 'Waiting to start', ?, ?, ?, ?, ?, ?)",
                    (src["id"], json.dumps(ids), src["grade"], src["subject"], board_for(conn, src), ai_client.model,
                     knowledge.EXTRACT_VERSION, now))
                started.append(cur.lastrowid)
        for job_id in started:
            t = threading.Thread(target=run_job, args=(job_id,), daemon=True)
            threads.append(t)
            t.start()
        return len(started)

    def kick_auto() -> None:
        """Called after an upload: look again once the delay has passed (and once at startup, for what was
        added while the app was off)."""
        if not (settings.ai.auto_read and ai_client.configured):
            return
        timer = threading.Timer(max(settings.ai.auto_read_delay, 0) + 1, auto_sweep)
        timer.daemon = True
        timer.start()

    app.state.auto_sweep = auto_sweep
    app.state.kick_auto = kick_auto
    kick_auto()

    app.state.wait_for_jobs = lambda: [t.join(timeout=30) for t in list(threads)]

    @app.get("/api/admin/library/{source_id}/ingest")
    def ingest_status(source_id: int, _: sqlite3.Row = Depends(current_admin)) -> dict[str, Any] | None:
        with db.session(settings.db_path) as conn:
            j = latest_jobs(conn).get(source_id)
            return job_view(conn, j) if j else None

    # ---- reviewing what was found -----------------------------------------------------------------

    @app.get("/api/admin/kb/candidates")
    def kb_review(status: str = "pending", source_id: int | None = None, _: sqlite3.Row = Depends(current_admin)) -> list[dict[str, Any]]:
        if status not in ("pending", "approved", "rejected"):
            raise HTTPException(422, "Unknown status")
        with db.session(settings.db_path) as conn:
            where, args = "c.status = ?", [status]
            if source_id is not None:
                where += " AND c.source_id = ?"
                args.append(source_id)
            rows = conn.execute(
                f"SELECT c.*, j.grade AS j_grade, j.subject AS j_subject, j.board AS j_board FROM kb_candidates c JOIN ingest_jobs j ON j.id = c.job_id"
                f" WHERE {where} ORDER BY c.job_id DESC, c.id", args).fetchall()
            groups: dict[int, dict[str, Any]] = {}
            for r in rows:
                g = groups.get(r["job_id"])
                if g is None:
                    job = conn.execute("SELECT * FROM ingest_jobs WHERE id = ?", (r["job_id"],)).fetchone()
                    src = conn.execute("SELECT title, kind FROM content_sources WHERE id = ?", (job["source_id"],)).fetchone()
                    g = groups[r["job_id"]] = {
                        "job": job_view(conn, job), "source_title": src["title"] if src else "(removed)", "grade": job["grade"],
                        "subject": job["subject"], "subject_name": SUBJECT_NAMES.get(job["subject"], job["subject"]),
                        "chapters": [{"no": no, "title": t} for no, t in sorted(chapters_of(job["grade"], job["subject"]))],
                        "candidates": [],
                    }
                g["candidates"].append(candidate_view(r, r["j_grade"], r["j_subject"], r["j_board"]))
            return list(groups.values())

    def get_candidate(conn: sqlite3.Connection, cid: int) -> tuple[sqlite3.Row, sqlite3.Row]:
        c = conn.execute("SELECT * FROM kb_candidates WHERE id = ?", (cid,)).fetchone()
        if c is None:
            raise HTTPException(404, "No such question")
        return c, conn.execute("SELECT * FROM ingest_jobs WHERE id = ?", (c["job_id"],)).fetchone()

    @app.patch("/api/admin/kb/candidates/{cid}")
    def kb_edit(cid: int, body: CandidateEdit, _: sqlite3.Row = Depends(current_admin)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            c, job = get_candidate(conn, cid)
            if c["status"] == "approved":
                raise HTTPException(409, "Take it back out of the question bank before editing it.")
            sets: dict[str, Any] = {}
            errors: dict[str, str] = {}
            data = body.model_dump(exclude_unset=True)
            if "qtype" in data:
                if data["qtype"] in knowledge.QUESTION_TYPES:
                    sets["qtype"] = data["qtype"]
                else:
                    errors["qtype"] = "Choose a question type."
            if "stem" in data:
                if (data["stem"] or "").strip():
                    sets["stem"] = data["stem"].strip()
                else:
                    errors["stem"] = "The question can't be empty."
            if "options" in data:
                sets["options"] = json.dumps([{"key": o["key"].upper(), "text": o["text"].strip()} for o in data["options"] or [] if o["text"].strip()])
            for key in ("answer", "explanation", "sub_topic"):
                if key in data:
                    sets[key] = (data[key] or "").strip() or None
            if "marks" in data:
                sets["marks"] = data["marks"] or None
            if "difficulty" in data:
                if data["difficulty"] in knowledge.DIFFICULTIES:
                    sets["difficulty"] = data["difficulty"]
                else:
                    errors["difficulty"] = "Choose easy, medium or hard."
            if "bloom_level" in data:
                if data["bloom_level"] in knowledge.BLOOMS:
                    sets["bloom_level"] = data["bloom_level"]
                else:
                    errors["bloom_level"] = "Choose a level."
            if "chapter_no" in data:
                if data["chapter_no"] is None or data["chapter_no"] in {no for no, _ in chapters_of(job["grade"], job["subject"])}:
                    sets["chapter_no"] = data["chapter_no"]
                else:
                    errors["chapter_no"] = "That chapter isn't in the question bank."
            if errors:
                raise HTTPException(422, {"message": "Please fix the highlighted fields.", "fields": errors})
            if sets:
                names = ", ".join(f"{k} = ?" for k in sets)
                conn.execute(f"UPDATE kb_candidates SET {names}, edited = 1 WHERE id = ?", (*sets.values(), cid))
            return candidate_view(conn.execute("SELECT * FROM kb_candidates WHERE id = ?", (cid,)).fetchone(), job["grade"], job["subject"], job["board"])

    def kb_path(q: dict[str, Any]) -> Path:
        return settings.kb_dir / f"grade{q['grade']}" / q["subject"] / f"ch{q['chapter_no']:02d}.json"

    def write_questions(path: Path, q: dict[str, Any] | None, remove_id: str | None = None) -> None:
        """Add a question to (or take one out of) a knowledge file, keeping meta.total_questions right."""
        with file_lock:
            doc = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"meta": {}, "questions": []}
            if remove_id:
                doc["questions"] = [x for x in doc["questions"] if x.get("id") != remove_id]
            if q is not None:
                doc["questions"].append(q)
            ref = q or (doc["questions"][0] if doc["questions"] else None)
            doc["meta"] = {"grade": ref["grade"], "subject": ref["subject"], "chapter_no": ref["chapter_no"],
                           "chapter_title": ref["chapter_title"], "textbook": "Added from uploaded papers and material",
                           "total_questions": len(doc["questions"]), "last_updated": date.today().isoformat()} if ref else doc["meta"]
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, path)

    def promote(conn: sqlite3.Connection, c: sqlite3.Row, job: sqlite3.Row, admin_id: int) -> str | None:
        """Approve one candidate into the bank. Returns the problem, or None when it went in."""
        item = candidate_view(c, job["grade"], job["subject"], job["board"])
        ch = bank().chapters.get(chapter_key(job["grade"], job["subject"], c["chapter_no"])) if c["chapter_no"] else None
        q, problem = knowledge.candidate_to_question(
            item, grade=job["grade"], subject=job["subject"], board=job["board"] or DEFAULT_BOARD,
            chapter_title=ch.title if ch else f"Chapter {c['chapter_no']}",
            source_id=c["source_id"], validator=validator)
        if q is None:
            return problem
        write_questions(kb_path(q), q)
        conn.execute("UPDATE kb_candidates SET status = 'approved', question_id = ?, decided_at = ?, decided_by = ? WHERE id = ?",
                     (q["id"], db.now(), admin_id, c["id"]))
        return None

    @app.post("/api/admin/kb/candidates/{cid}/approve")
    def kb_approve(cid: int, admin: sqlite3.Row = Depends(current_admin)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            c, job = get_candidate(conn, cid)
            if c["status"] == "approved":
                raise HTTPException(409, "That is already in the question bank.")
            problem = promote(conn, c, job, admin["id"])
            if problem:
                raise HTTPException(422, {"message": problem, "fields": {}})
            reload()
            return candidate_view(conn.execute("SELECT * FROM kb_candidates WHERE id = ?", (cid,)).fetchone(), job["grade"], job["subject"], job["board"])

    @app.post("/api/admin/kb/candidates/{cid}/reject")
    def kb_reject(cid: int, admin: sqlite3.Row = Depends(current_admin)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            c, job = get_candidate(conn, cid)
            if c["status"] != "pending":
                raise HTTPException(409, "Only a question that is waiting can be rejected.")
            conn.execute("UPDATE kb_candidates SET status = 'rejected', decided_at = ?, decided_by = ? WHERE id = ?", (db.now(), admin["id"], cid))
            return candidate_view(conn.execute("SELECT * FROM kb_candidates WHERE id = ?", (cid,)).fetchone(), job["grade"], job["subject"], job["board"])

    @app.post("/api/admin/kb/candidates/{cid}/reopen")
    def kb_reopen(cid: int, _: sqlite3.Row = Depends(current_admin)) -> dict[str, Any]:
        """Put a rejected question back to waiting, or take an approved one back out of the question bank."""
        with db.session(settings.db_path) as conn:
            c, job = get_candidate(conn, cid)
            if c["status"] == "pending":
                raise HTTPException(409, "That is already waiting.")
            if c["status"] == "approved" and c["question_id"]:
                q = bank().questions.get(c["question_id"])
                if q is not None:
                    write_questions(kb_path(q), None, remove_id=q["id"])
                    reload()
            conn.execute("UPDATE kb_candidates SET status = 'pending', question_id = NULL, decided_at = NULL, decided_by = NULL WHERE id = ?", (cid,))
            return candidate_view(conn.execute("SELECT * FROM kb_candidates WHERE id = ?", (cid,)).fetchone(), job["grade"], job["subject"], job["board"])

    @app.post("/api/admin/kb/jobs/{job_id}/approve-ready")
    def kb_approve_ready(job_id: int, admin: sqlite3.Row = Depends(current_admin)) -> dict[str, Any]:
        """Approve every waiting question that is complete and doesn't depend on a picture. The owner chooses to press this."""
        added = skipped = 0
        with db.session(settings.db_path) as conn:
            job = conn.execute("SELECT * FROM ingest_jobs WHERE id = ?", (job_id,)).fetchone()
            if job is None:
                raise HTTPException(404, "No such job")
            for c in conn.execute("SELECT * FROM kb_candidates WHERE job_id = ? AND status = 'pending' ORDER BY id", (job_id,)).fetchall():
                if c["needs_figure"] or promote(conn, c, job, admin["id"]):
                    skipped += 1
                else:
                    added += 1
            if added:
                reload()
        return {"approved": added, "left": skipped}
