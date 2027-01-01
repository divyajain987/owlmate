"""The parent's paper generator: pick a child, subject and chapters, choose the sections, preview the paper and
download it as a PDF (with or without the answer key)."""

from __future__ import annotations

import json
import random
import re
import sqlite3
from typing import Any, Callable

import tempfile
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from . import assignments, db, knowledge, paper_layouts, paper_library as library, paper_pdf, paper_template, papers
from .ai import AiClient, AiError
from .qbank import BOARDS, QTYPE_GROUPS, SUBJECT_NAMES, QuestionBank

BOARD_NAMES = {"CBSE": "CBSE", "ICSE": "ICSE", "STATE": "State board", "OTHER": "Other board"}


class SectionIn(BaseModel):
    """One section of a test. kind: questions from the bank (with a group), a task from the library (passage, writing,
    map, diagram), or the parent's own typed questions."""
    kind: str = Field(default="bank", pattern="^(bank|passage|writing|map|diagram|own)$")
    group: str | None = Field(default=None, pattern="^(objective|short|long)$")
    title: str = Field(default="", max_length=80)
    count: int = Field(default=0, ge=0, le=papers.MAX_QUESTIONS)
    marks_each: float = Field(default=1, ge=0.5, le=50)
    topic: str = Field(default="", max_length=20)  # for writing: letter, story, notice, essay, dialogue, sentences
    text: list[str] = Field(default_factory=list, max_length=20)  # for the parent's own questions: one per entry
    chapters: list[int] = Field(default_factory=list, max_length=80)  # for an exam-style section: pick questions from these chapter numbers
    themes: list[str] = Field(default_factory=list, max_length=30)  # for an exam-style section: pick questions whose sub-topic has one of these


class AssignIn(BaseModel):
    student_ids: list[int] = Field(min_length=1, max_length=10)
    due_at: str = Field(max_length=20)  # the local date and time to finish by, like 2026-12-30T18:00
    note: str = Field(default="", max_length=300)


class PaperIn(BaseModel):
    student_id: int
    subject: str = Field(max_length=30)
    chapter_keys: list[str] = Field(min_length=1, max_length=60)
    sections: list[SectionIn] = Field(min_length=1, max_length=12)
    mix: dict[str, int] = Field(default_factory=lambda: dict(papers.DEFAULT_MIX))
    target_marks: float | None = Field(default=None, ge=1, le=1000)  # the marks the test should come to (from a template)
    layout_id: str = Field(default="", max_length=40)  # an exam-style layout the sections came from (cyclic test, term exam)
    title: str = Field(default="", max_length=120)
    school: str = Field(default="", max_length=120)
    exam_name: str = Field(default="", max_length=100)
    duration: str = Field(default="", max_length=40)
    instructions: list[str] = Field(default_factory=list, max_length=12)


def register(
    app: FastAPI, *, settings: Any, state: dict[str, QuestionBank], current_parent: Callable[..., sqlite3.Row],
    child_of: Callable[..., sqlite3.Row], approved_ids: Callable[[sqlite3.Connection], Any], ai_client: AiClient,
    current_child: Callable[..., sqlite3.Row], notify_parent: Callable[..., None], now: Callable[[], Any],
) -> None:
    def bank() -> QuestionBank:
        return state["bank"]

    def paper_of(conn: sqlite3.Connection, parent: sqlite3.Row, paper_id: int) -> sqlite3.Row:
        r = conn.execute("SELECT * FROM papers WHERE id = ? AND parent_id = ?", (paper_id, parent["id"])).fetchone()
        if r is None:
            raise HTTPException(404, "No such paper")
        return r

    def view(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
        child = conn.execute("SELECT * FROM students WHERE id = ?", (row["student_id"],)).fetchone()
        head = json.loads(row["head"])
        paper = papers.assemble(bank(), json.loads(row["layout"]), head)
        return {**paper, "id": row["id"], "warnings": json.loads(row["warnings"]), "created_at": row["created_at"],
                "for": child["first_name"] if child else None, "student_id": row["student_id"]}

    @app.get("/api/parent/papers/bank")
    def paper_bank(student_id: int, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        """What this child's papers can be made from: their grade and board's chapters, with how many questions of each kind."""
        with db.session(settings.db_path) as conn:
            child = child_of(conn, parent, student_id)
            approved = approved_ids(conn)
        subjects: dict[str, dict[str, Any]] = {}
        for ch in bank().chapters.values():
            if ch.grade != child["grade"]:
                continue
            live = ch.live_questions(approved, child["board"])
            if not live:
                continue
            counts = {g: 0 for g in QTYPE_GROUPS}
            from .qbank import question_group

            for q in live:
                counts[question_group(q)] += 1
            sub = subjects.setdefault(ch.subject, {
                "subject": ch.subject, "name": SUBJECT_NAMES.get(ch.subject, ch.subject), "chapters": [],
                # the extra kinds of section this subject can have, and the kinds of writing task there are
                "section_kinds": [{"kind": k, "title": library.KINDS[k]["title"]} for k in library.kinds_for(ch.subject)],
                "writing_topics": library.writing_topics(ch.subject)})
            sub["chapters"].append({"key": ch.key, "chapter_no": ch.chapter_no, "title": ch.title, "counts": counts, "total": len(live)})
        return {"student": {"id": child["id"], "first_name": child["first_name"], "grade": child["grade"],
                            "board": child["board"], "board_name": BOARD_NAMES.get(child["board"], child["board"]),
                            "school": child["school"]},
                "subjects": list(subjects.values())}

    @app.get("/api/parent/papers/layouts")
    def paper_layouts_for(subject: str, parent: sqlite3.Row = Depends(current_parent)) -> list[dict[str, Any]]:
        """The exam-style layouts for a subject: the cyclic test (25 marks) and the term or semester exam (80 marks)."""
        if subject not in SUBJECT_NAMES:
            raise HTTPException(404, "No such subject")
        out = paper_layouts.layouts_for(subject)
        # papers the parent (or the app owner) kept in the content library "to make a layout from"
        with db.session(settings.db_path) as conn:
            rows = conn.execute(
                "SELECT id, title, exam_name, layout FROM content_sources WHERE make_layout = 1 AND layout IS NOT NULL AND subject = ?"
                " AND (parent_id = ? OR parent_id IS NULL) ORDER BY id DESC", (subject, parent["id"])).fetchall()
        for r in rows:
            lay = paper_layouts.from_saved(r["id"], r["exam_name"] or r["title"], json.loads(r["layout"]))
            if lay["sections"]:
                out.insert(0, {**lay, "subject": subject})
        return out

    @app.post("/api/parent/papers", status_code=201)
    def make_paper(body: PaperIn, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        if body.subject not in SUBJECT_NAMES:
            raise HTTPException(422, {"message": "Choose a subject.", "fields": {"subject": "Choose a subject."}})
        allowed = library.kinds_for(body.subject)
        sections = []
        for i, s in enumerate(body.sections, 1):
            where = f"Section {i}"
            if s.kind == "bank":
                if s.group is None:
                    raise HTTPException(422, {"message": f"{where}: choose objective, short answer or long answer.", "fields": {"sections": f"{where} needs a kind of question."}})
            elif s.kind != "own" and s.kind not in allowed:
                raise HTTPException(422, {"message": f"{where}: {library.KINDS[s.kind]['title']} is not offered for this subject.", "fields": {"sections": "That section isn't for this subject."}})
            if s.kind == "own":
                lines = [t.strip() for t in s.text if t.strip()]
                if any(len(t) > 400 for t in lines):
                    raise HTTPException(422, {"message": f"{where}: a question is too long (at most 400 characters).", "fields": {"sections": "A question is too long."}})
                data = s.model_dump()
                data["text"], data["count"] = lines, len(lines)
            else:
                data = s.model_dump()
                if s.kind == "writing" and s.topic and s.topic not in library.WRITING_TOPICS:
                    raise HTTPException(422, {"message": f"{where}: choose a kind of writing from the list.", "fields": {"sections": "Unknown kind of writing."}})
            if data["count"] > 0:
                sections.append(data)
        if not sections:
            raise HTTPException(422, {"message": "Ask for at least one question.", "fields": {"sections": "Ask for at least one question."}})
        if sum(s["count"] for s in sections) > papers.MAX_QUESTIONS:
            raise HTTPException(422, {"message": f"A test can have at most {papers.MAX_QUESTIONS} questions.", "fields": {"sections": "Too many questions."}})
        mix = {k: max(int(v), 0) for k, v in body.mix.items() if k in papers.LEVELS}
        if sum(mix.values()) <= 0:
            raise HTTPException(422, {"message": "Give the easy, medium and hard mix some weight.", "fields": {"mix": "Give some weight to a level."}})
        with db.session(settings.db_path) as conn:
            child = child_of(conn, parent, body.student_id)
            approved = approved_ids(conn)
            chapters = []
            for key in dict.fromkeys(body.chapter_keys):
                ch = bank().chapter(key)
                if ch is None or ch.grade != child["grade"] or ch.subject != body.subject:
                    raise HTTPException(404, "One of those chapters isn't available for this child and subject.")
                chapters.append(ch)
            chapters.sort(key=lambda c: c.chapter_no)
            avoid: set[str] = set()
            for r in conn.execute("SELECT layout FROM papers WHERE student_id = ?", (child["id"],)):
                for sec in json.loads(r["layout"]):
                    avoid |= set(sec["ids"])
            pool = papers.pool_for(bank(), approved, chapters, child["board"])
            layout, warnings = papers.choose(pool, sections, mix, avoid, random.Random(), body.subject, frozenset(c.chapter_no for c in chapters))
            if not layout or not any(sec["ids"] or sec.get("items") for sec in layout):
                raise HTTPException(409, "No questions of those kinds were found in those chapters. Choose more chapters or other kinds.")
            subject_name = SUBJECT_NAMES[body.subject]
            title = body.title.strip() or f"{subject_name} practice test"
            instructions = [i.strip() for i in body.instructions if i.strip()] or [
                "Answer all the questions.", "Write neatly. Marks are shown against each question.",
                "For multiple choice questions, write the letter of the correct option."]
            head = {
                "title": title, "subject": body.subject, "subject_name": subject_name, "grade": child["grade"],
                "board": child["board"], "board_name": BOARD_NAMES.get(child["board"], child["board"]),
                "school": body.school.strip() or None, "exam_name": body.exam_name.strip() or None,
                "duration": body.duration.strip() or None, "instructions": instructions,
                "chapters": [{"chapter_no": c.chapter_no, "title": c.title} for c in chapters],
            }
            paper = papers.assemble(bank(), layout, head)
            chosen_layout = None
            if body.layout_id:
                chosen_layout = next((l for l in paper_layouts_for(body.subject, parent) if l["id"] == body.layout_id), None)
            if chosen_layout:
                score = paper_layouts.similarity(paper["sections"], paper_layouts.expected_marks(body.subject, chosen_layout))
                head["layout"] = {"id": chosen_layout["id"], "name": chosen_layout["name"], "total_marks": chosen_layout["total_marks"], "similarity": score}
                if score < 80:
                    warnings.append(f"This paper's split of marks is {score}% like \"{chosen_layout['name']}\". The bank may not have enough "
                                    "questions of some kind in these chapters: add chapters, or change the sections.")
            if body.target_marks and abs(paper["total_marks"] - body.target_marks) > 0.01:
                what = "The layout" if body.layout_id else "Your template"
                warnings.append(f"{what} has {body.target_marks:g} marks but this test comes to {paper['total_marks']:g}: the questions "
                                "found are worth different marks from the layout's. Change the marks each, or the counts, and make it again.")
            cur = conn.execute(
                "INSERT INTO papers (parent_id, student_id, title, subject, head, layout, warnings, total_marks, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (parent["id"], child["id"], title, body.subject, json.dumps(head), json.dumps(layout), json.dumps(warnings),
                 paper["total_marks"], db.now()))
            return view(conn, conn.execute("SELECT * FROM papers WHERE id = ?", (cur.lastrowid,)).fetchone())

    MAX_TEMPLATE = 20 * 1024 * 1024

    @app.post("/api/parent/papers/template")
    async def read_template(
        file: UploadFile = File(...), use_ai: str = Form(""), parent: sqlite3.Row = Depends(current_parent),
    ) -> dict[str, Any]:
        """Learn the shape of an old paper (its total marks and how many questions of each kind) so a new test can
        follow it. A paper with real text is read here on this computer; a scan or photo is sent to Claude only if
        the parent said yes (use_ai). Nothing is saved."""
        data = await file.read(MAX_TEMPLATE + 1)
        if len(data) > MAX_TEMPLATE:
            raise HTTPException(413, "That file is too big (the limit is 20 MB).")
        if data.startswith(b"%PDF-"):
            ext = "pdf"
        elif data[:8] == b"\x89PNG\r\n\x1a\n":
            ext = "png"
        elif data[:3] == b"\xff\xd8\xff":
            ext = "jpg"
        elif b"\x00" not in data[:8192]:
            ext = "txt"
        else:
            raise HTTPException(422, "That doesn't look like a PDF, a picture or a text file.")
        text = ""
        if ext == "txt":
            text = data.decode("utf-8-sig", errors="replace")
        elif ext == "pdf":
            from io import BytesIO

            from pypdf import PdfReader
            from pypdf.errors import PyPdfError

            try:
                reader = PdfReader(BytesIO(data))
                if reader.is_encrypted and not reader.decrypt(""):
                    raise HTTPException(422, "That PDF is locked, so it can't be read.")
                text = "\n".join((p.extract_text() or "") for p in reader.pages[:40])
            except HTTPException:
                raise
            except (PyPdfError, ValueError, OSError, KeyError, RecursionError):
                raise HTTPException(422, "That PDF couldn't be read.") from None
        found = paper_template.analyse_text(text) if len(text.strip()) >= 40 else None
        if found:
            return found
        if not use_ai:
            raise HTTPException(422, {
                "code": "needs_ai",
                "message": ("The questions couldn't be told apart from the text: this looks like a scan or photo, or the layout isn't a "
                            "usual one. Tick the box to let Claude read the pages (they are sent to Anthropic and not kept), or "
                            "choose the sections yourself."),
            })
        if not ai_client.configured:
            raise HTTPException(409, {"code": "ai_not_configured", "message": "Reading a scan needs the Claude API key, which isn't set up yet. "
                                      "Choose the sections yourself, or ask the app owner to add the key."})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / f"template.{ext}"
            path.write_bytes(data)
            try:
                blocks, _ = knowledge.build_blocks([{"path": path, "ext": ext, "title": "Template paper"}], None, None, settings.ai.max_pages)
                raw, _usage = knowledge.extract(ai_client, blocks, mode="extract", grade=6, subject_name="the subject", chapters=[])
            except AiError as exc:
                raise HTTPException(502, str(exc)) from exc
        profile, questions = knowledge.clean_result(raw, set())
        result = paper_template.from_ai(profile, questions)
        if result is None:
            raise HTTPException(422, "No questions could be found in that file. Choose the sections yourself.")
        return result

    @app.get("/api/parent/papers")
    def list_papers(parent: sqlite3.Row = Depends(current_parent)) -> list[dict[str, Any]]:
        with db.session(settings.db_path) as conn:
            rows = conn.execute(
                "SELECT p.id, p.title, p.subject, p.total_marks, p.created_at, p.layout, s.first_name FROM papers p"
                " JOIN students s ON s.id = p.student_id WHERE p.parent_id = ? ORDER BY p.id DESC LIMIT 50", (parent["id"],)).fetchall()
        return [{"id": r["id"], "title": r["title"], "subject_name": SUBJECT_NAMES.get(r["subject"], r["subject"]),
                 "total_marks": r["total_marks"], "created_at": r["created_at"], "for": r["first_name"],
                 "questions": sum(len(s["ids"]) for s in json.loads(r["layout"]))} for r in rows]

    @app.get("/api/parent/papers/{paper_id}")
    def get_paper(paper_id: int, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            return view(conn, paper_of(conn, parent, paper_id))

    @app.get("/api/parent/papers/{paper_id}/pdf")
    def paper_file(paper_id: int, answers: bool = False, parent: sqlite3.Row = Depends(current_parent)) -> Response:
        with db.session(settings.db_path) as conn:
            paper = view(conn, paper_of(conn, parent, paper_id))
        try:
            data = paper_pdf.render(paper, include_answers=answers)
        except paper_pdf.NoFont as exc:
            raise HTTPException(500, str(exc)) from exc
        name = re.sub(r"[^A-Za-z0-9]+", "-", paper["title"]).strip("-").lower() or "paper"
        return Response(data, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{name}{"-with-answers" if answers else ""}.pdf"',
                                 "Cache-Control": "no-store"})

    @app.delete("/api/parent/papers/{paper_id}", status_code=204)
    def delete_paper(paper_id: int, parent: sqlite3.Row = Depends(current_parent)) -> None:
        with db.session(settings.db_path) as conn:
            paper_of(conn, parent, paper_id)
            conn.execute("DELETE FROM papers WHERE id = ?", (paper_id,))


    # ---- assigning a test to children ------------------------------------------------------------------
    def assignment_view(r: sqlite3.Row, current: Any) -> dict[str, Any]:
        due = assignments.parse_due(r["due_at"])
        return {
            "id": r["id"], "paper_id": r["paper_id"], "title": r["title"], "student_id": r["student_id"], "child": r["first_name"],
            "subject_name": SUBJECT_NAMES.get(r["subject"], r["subject"]), "total_marks": r["total_marks"],
            "due_at": r["due_at"], "due_label": assignments.pretty(due) if due else r["due_at"], "note": r["note"], "status": r["status"],
            "overdue": r["status"] == "assigned" and due is not None and due < current, "done_at": r["done_at"],
            "assigned_at": r["assigned_at"],
            "submission": r["sub_status"],  # None, "submitted" (answers handed in) or "marked"
            "awarded": r["sub_awarded"],
        }

    ASSIGN_SQL = ("SELECT a.*, p.title, p.subject, p.total_marks, p.layout, s.first_name,"
                  " (SELECT status FROM test_submissions t WHERE t.assignment_id = a.id) AS sub_status,"
                  " (SELECT total_awarded FROM test_submissions t WHERE t.assignment_id = a.id) AS sub_awarded FROM paper_assignments a"
                  " JOIN papers p ON p.id = a.paper_id JOIN students s ON s.id = a.student_id")

    def run_sweep(conn: sqlite3.Connection) -> int:
        return assignments.sweep(conn, now(), db.now(), notify_parent)

    app.state.sweep_assignments = run_sweep

    @app.post("/api/parent/papers/{paper_id}/assign")
    def assign_paper(paper_id: int, body: AssignIn, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        due = assignments.parse_due(body.due_at)
        if due is None:
            raise HTTPException(422, {"message": "Choose the date and time to finish by.", "fields": {"due_at": "Choose a date and time."}})
        if due <= now():
            raise HTTPException(422, {"message": "That date and time has already passed. Choose a later one.", "fields": {"due_at": "Choose a time in the future."}})
        due_text = due.strftime(assignments.FORMAT)
        warnings: list[str] = []
        with db.session(settings.db_path) as conn:
            paper_row = paper_of(conn, parent, paper_id)
            head = json.loads(paper_row["head"])
            paper_total = paper_row["total_marks"]
            count = sum(len(s.get("ids") or s.get("items") or []) for s in json.loads(paper_row["layout"]))
            stamp = db.now()
            for sid in dict.fromkeys(body.student_ids):
                child = child_of(conn, parent, sid)
                if child["grade"] != head["grade"] or child["board"] != head["board"]:
                    warnings.append(f"{child['first_name']} is in Grade {child['grade']} ({child['board']}), but this test was made for Grade "
                                    f"{head['grade']} ({head['board']}).")
                conn.execute(
                    "INSERT INTO paper_assignments (paper_id, student_id, parent_id, due_at, note, status, assigned_at) VALUES (?, ?, ?, ?, ?, 'assigned', ?)"
                    " ON CONFLICT(paper_id, student_id) DO UPDATE SET due_at = excluded.due_at, note = excluded.note, status = 'assigned',"
                    " assigned_at = excluded.assigned_at, done_at = NULL",
                    (paper_id, sid, parent["id"], due_text, body.note.strip() or None, stamp))
                a = conn.execute("SELECT id FROM paper_assignments WHERE paper_id = ? AND student_id = ?", (paper_id, sid)).fetchone()
                assignments.clear_notices(conn, a["id"], stamp, "child")  # an earlier alert for the same test is replaced
                conn.execute("DELETE FROM notices WHERE assignment_id = ? AND recipient = 'child'", (a["id"],))
                assignments.child_notice(
                    conn, sid, a["id"], "test_assigned", f"New practice test: {paper_row['title']}",
                    f"{parent['first_name']} gave you a practice test: {head['subject_name']}, {count} questions, {paper_total:g} marks. "
                    f"Please finish it by {assignments.pretty(due)}." + (f" Note: {body.note.strip()}" if body.note.strip() else ""), stamp)
            rows = conn.execute(ASSIGN_SQL + " WHERE a.paper_id = ? AND a.parent_id = ? ORDER BY s.first_name", (paper_id, parent["id"])).fetchall()
            return {"assignments": [assignment_view(r, now()) for r in rows], "warnings": warnings}

    @app.get("/api/parent/papers/{paper_id}/assignments")
    def paper_assignments(paper_id: int, parent: sqlite3.Row = Depends(current_parent)) -> list[dict[str, Any]]:
        with db.session(settings.db_path) as conn:
            paper_of(conn, parent, paper_id)
            run_sweep(conn)
            rows = conn.execute(ASSIGN_SQL + " WHERE a.paper_id = ? AND a.parent_id = ? AND a.status != 'cancelled' ORDER BY s.first_name",
                                (paper_id, parent["id"])).fetchall()
        return [assignment_view(r, now()) for r in rows]

    @app.delete("/api/parent/papers/{paper_id}/assignments/{student_id}", status_code=204)
    def cancel_assignment(paper_id: int, student_id: int, parent: sqlite3.Row = Depends(current_parent)) -> None:
        with db.session(settings.db_path) as conn:
            a = conn.execute("SELECT id FROM paper_assignments WHERE paper_id = ? AND student_id = ? AND parent_id = ?",
                             (paper_id, student_id, parent["id"])).fetchone()
            if a is None:
                raise HTTPException(404, "That test wasn't given to that child")
            conn.execute("UPDATE paper_assignments SET status = 'cancelled' WHERE id = ?", (a["id"],))
            assignments.clear_notices(conn, a["id"], db.now())

    @app.get("/api/parent/assignments")
    def all_assignments(parent: sqlite3.Row = Depends(current_parent)) -> list[dict[str, Any]]:
        with db.session(settings.db_path) as conn:
            run_sweep(conn)
            rows = conn.execute(ASSIGN_SQL + " WHERE a.parent_id = ? AND a.status != 'cancelled'"
                                " ORDER BY (a.status = 'assigned') DESC, a.due_at DESC LIMIT 100", (parent["id"],)).fetchall()
        return [assignment_view(r, now()) for r in rows]

    # ---- what a child sees ---------------------------------------------------------------------------
    def mine(conn: sqlite3.Connection, student: sqlite3.Row, assignment_id: int) -> sqlite3.Row:
        r = conn.execute(ASSIGN_SQL + " WHERE a.id = ? AND a.student_id = ? AND a.status != 'cancelled'", (assignment_id, student["id"])).fetchone()
        if r is None:
            raise HTTPException(404, "No such test")
        return r

    @app.get("/api/tests")
    def my_tests(student: sqlite3.Row = Depends(current_child)) -> list[dict[str, Any]]:
        with db.session(settings.db_path) as conn:
            run_sweep(conn)
            rows = conn.execute(ASSIGN_SQL + " WHERE a.student_id = ? AND a.status != 'cancelled'"
                                " ORDER BY (a.status = 'assigned') DESC, a.due_at, a.id", (student["id"],)).fetchall()
        return [assignment_view(r, now()) for r in rows]

    @app.get("/api/tests/{assignment_id}/pdf")
    def my_test_file(assignment_id: int, student: sqlite3.Row = Depends(current_child)) -> Response:
        with db.session(settings.db_path) as conn:
            a = mine(conn, student, assignment_id)
            paper = view(conn, conn.execute("SELECT * FROM papers WHERE id = ?", (a["paper_id"],)).fetchone())
        try:
            data = paper_pdf.render(paper, include_answers=False)  # a child never gets the answer key
        except paper_pdf.NoFont as exc:
            raise HTTPException(500, str(exc)) from exc
        name = re.sub(r"[^A-Za-z0-9]+", "-", paper["title"]).strip("-").lower() or "test"
        return Response(data, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{name}.pdf"', "Cache-Control": "no-store"})

    @app.post("/api/tests/{assignment_id}/done")
    def finish_test(assignment_id: int, student: sqlite3.Row = Depends(current_child)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            a = mine(conn, student, assignment_id)
            if a["status"] == "done":
                raise HTTPException(409, "You already marked that one done.")
            stamp = db.now()
            conn.execute("UPDATE paper_assignments SET status = 'done', done_at = ? WHERE id = ?", (stamp, assignment_id))
            assignments.clear_notices(conn, assignment_id, stamp)
            late = assignments.parse_due(a["due_at"]) is not None and assignments.parse_due(a["due_at"]) < now()
            notify_parent(conn, a["parent_id"], "test_done", f"{student['first_name']} finished a practice test",
                          f"{student['first_name']} marked “{a['title']}” as done" + (" (after the due time)." if late else "."),
                          assignment_id=assignment_id, link="/parent/study-plans/#tests", link_label="See the practice tests")
            return assignment_view(mine(conn, student, assignment_id), now())
