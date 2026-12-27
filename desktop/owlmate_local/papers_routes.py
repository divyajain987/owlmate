"""The parent's paper generator: pick a child, subject and chapters, choose the sections, preview the paper and
download it as a PDF (with or without the answer key)."""

from __future__ import annotations

import json
import random
import re
import sqlite3
from typing import Any, Callable

from fastapi import Depends, FastAPI, HTTPException, Response
from pydantic import BaseModel, Field

from . import db, paper_pdf, papers
from .qbank import BOARDS, QTYPE_GROUPS, SUBJECT_NAMES, QuestionBank

BOARD_NAMES = {"CBSE": "CBSE", "ICSE": "ICSE", "STATE": "State board", "OTHER": "Other board"}


class SectionIn(BaseModel):
    group: str = Field(pattern="^(objective|short|long)$")
    count: int = Field(ge=0, le=papers.MAX_QUESTIONS)
    marks_each: float = Field(default=1, ge=0.5, le=20)


class PaperIn(BaseModel):
    student_id: int
    subject: str = Field(max_length=30)
    chapter_keys: list[str] = Field(min_length=1, max_length=60)
    sections: list[SectionIn] = Field(min_length=1, max_length=3)
    mix: dict[str, int] = Field(default_factory=lambda: dict(papers.DEFAULT_MIX))
    title: str = Field(default="", max_length=120)
    school: str = Field(default="", max_length=120)
    exam_name: str = Field(default="", max_length=100)
    duration: str = Field(default="", max_length=40)
    instructions: list[str] = Field(default_factory=list, max_length=12)


def register(
    app: FastAPI, *, settings: Any, state: dict[str, QuestionBank], current_parent: Callable[..., sqlite3.Row],
    child_of: Callable[..., sqlite3.Row], approved_ids: Callable[[sqlite3.Connection], Any],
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
            sub = subjects.setdefault(ch.subject, {"subject": ch.subject, "name": SUBJECT_NAMES.get(ch.subject, ch.subject), "chapters": []})
            sub["chapters"].append({"key": ch.key, "chapter_no": ch.chapter_no, "title": ch.title, "counts": counts, "total": len(live)})
        return {"student": {"id": child["id"], "first_name": child["first_name"], "grade": child["grade"],
                            "board": child["board"], "board_name": BOARD_NAMES.get(child["board"], child["board"]),
                            "school": child["school"]},
                "subjects": list(subjects.values())}

    @app.post("/api/parent/papers", status_code=201)
    def make_paper(body: PaperIn, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        if body.subject not in SUBJECT_NAMES:
            raise HTTPException(422, {"message": "Choose a subject.", "fields": {"subject": "Choose a subject."}})
        if sum(s.count for s in body.sections) < 1:
            raise HTTPException(422, {"message": "Ask for at least one question.", "fields": {"sections": "Ask for at least one question."}})
        if sum(s.count for s in body.sections) > papers.MAX_QUESTIONS:
            raise HTTPException(422, {"message": f"A paper can have at most {papers.MAX_QUESTIONS} questions.", "fields": {"sections": "Too many questions."}})
        if len({s.group for s in body.sections}) != len(body.sections):
            raise HTTPException(422, "Each kind of question can be in the paper once.")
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
            sections = [s.model_dump() for s in body.sections]
            layout, warnings = papers.choose(pool, sections, mix, avoid, random.Random())
            if not layout or not any(sec["ids"] for sec in layout):
                raise HTTPException(409, "No questions of those kinds were found in those chapters. Choose more chapters or other kinds.")
            subject_name = SUBJECT_NAMES[body.subject]
            title = body.title.strip() or f"{subject_name} practice paper"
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
            cur = conn.execute(
                "INSERT INTO papers (parent_id, student_id, title, subject, head, layout, warnings, total_marks, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (parent["id"], child["id"], title, body.subject, json.dumps(head), json.dumps(layout), json.dumps(warnings),
                 paper["total_marks"], db.now()))
            return view(conn, conn.execute("SELECT * FROM papers WHERE id = ?", (cur.lastrowid,)).fetchone())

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
