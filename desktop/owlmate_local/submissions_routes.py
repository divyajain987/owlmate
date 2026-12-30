"""Handwritten answers to a practice test, and the parent's marks for them.

A child does an assigned test on paper, then adds photos or a scan of the answers (or a parent adds them). Adding them unlocks
the answer key for that test on the child's Answer Key tab. For now a parent marks by hand: they open the answer key for the
test, enter the marks the child earned for each question, and may upload the marked sheet so grading can be learned later (only
kept for that with the parent's tick). A marked test is also recorded as a finished round of right and wrong answers, so the
progress report can show strengths and weaknesses by topic.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
from pathlib import Path
from typing import Any, Callable

from fastapi import Depends, FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import assignments, db, paper_pdf, papers, rewards
from .qbank import SUBJECT_NAMES, QuestionBank, chapter_key

MAX_FILES = 12
MAX_FILE_BYTES = 12 * 1024 * 1024
HALF_OR_MORE = 0.5  # as in practice: half the marks or more counts as right for progress


class MarkIn(BaseModel):
    question_id: str = Field(max_length=60)
    awarded: float = Field(ge=0, le=1000)
    chapter_key: str | None = Field(default=None, max_length=40)  # for a question that isn't from the bank: the chapter it belongs to


class MarksIn(BaseModel):
    marks: list[MarkIn] = Field(max_length=200)
    finish: bool = False  # false keeps a draft; true needs every question marked and closes the marking


def register(
    app: FastAPI, *, settings: Any, state: dict[str, QuestionBank], current_parent: Callable[..., sqlite3.Row],
    current_child: Callable[..., sqlite3.Row], notify_parent: Callable[..., None], now: Callable[[], Any],
    today: Callable[[], Any], approved_ids: Callable[[sqlite3.Connection], Any], reward_checks: Callable[..., Any],
) -> None:
    folder = settings.library_dir.parent / "submissions"

    def bank() -> QuestionBank:
        return state["bank"]

    # ---- helpers ---------------------------------------------------------------------------------------
    def clean_name(name: str | None) -> str:
        base = os.path.basename((name or "").replace("\\", "/")).strip()
        base = re.sub(r"[^A-Za-z0-9._ ()-]", "_", base)[:120].strip(" .")
        return base or "sheet"

    def sniff(path: Path) -> tuple[str, str] | None:
        with path.open("rb") as f:
            head = f.read(16)
        if head.startswith(b"%PDF-"):
            return "pdf", "application/pdf"
        if head.startswith(b"\x89PNG\r\n\x1a\n"):
            return "png", "image/png"
        if head[:3] == b"\xff\xd8\xff":
            return "jpg", "image/jpeg"
        return None

    def keep_files(conn: sqlite3.Connection, submission_id: int, files: list[UploadFile], kind: str, learn_ok: bool) -> int:
        if not files:
            raise HTTPException(422, "Choose at least one picture or PDF.")
        if len(files) > MAX_FILES:
            raise HTTPException(422, f"Add at most {MAX_FILES} files at a time.")
        folder.mkdir(parents=True, exist_ok=True)
        rows: list[tuple[Any, ...]] = []
        for f in files:
            incoming = folder / f".incoming-{secrets.token_hex(8)}"
            sha, size = hashlib.sha256(), 0
            try:
                with incoming.open("wb") as out:
                    while chunk := f.file.read(1024 * 1024):
                        size += len(chunk)
                        if size > MAX_FILE_BYTES:
                            raise HTTPException(413, f"“{clean_name(f.filename)}” is too big (the limit is {MAX_FILE_BYTES // (1024 * 1024)} MB). Make the picture smaller.")
                        sha.update(chunk)
                        out.write(chunk)
                if size == 0:
                    raise HTTPException(422, f"“{clean_name(f.filename)}” is empty.")
                found = sniff(incoming)
                if found is None:
                    raise HTTPException(422, f"“{clean_name(f.filename)}” isn't a picture or PDF. Add PNG, JPG or PDF files.")
                ext, mime = found
                digest = sha.hexdigest()
                dest = folder / f"{digest[:2]}" / f"{digest}.{ext}"
                dest.parent.mkdir(parents=True, exist_ok=True)
                os.replace(incoming, dest)
                rows.append((submission_id, kind, clean_name(f.filename), f"{digest[:2]}/{digest}.{ext}", mime, size, digest,
                             int(learn_ok), db.now()))
            finally:
                incoming.unlink(missing_ok=True)
        conn.executemany(
            "INSERT INTO submission_files (submission_id, kind, file_name, stored_as, mime, bytes, sha256, learn_ok, uploaded_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
        return len(rows)

    ASSIGN = ("SELECT a.*, p.title, p.subject, p.layout, p.head, p.total_marks, p.student_id AS paper_student, s.first_name"
              " FROM paper_assignments a JOIN papers p ON p.id = a.paper_id JOIN students s ON s.id = a.student_id")

    def paper_of(conn: sqlite3.Connection, a: sqlite3.Row) -> dict[str, Any]:
        child = conn.execute("SELECT * FROM students WHERE id = ?", (a["student_id"],)).fetchone()
        paper = papers.assemble(bank(), json.loads(a["layout"]), json.loads(a["head"]))
        return {**paper, "id": a["paper_id"], "title": a["title"], "for": child["first_name"] if child else None,
                "student_id": a["student_id"], "warnings": []}

    def questions_of(paper: dict[str, Any]) -> list[dict[str, Any]]:
        out = []
        for sec in paper["sections"]:
            for q in sec["questions"]:
                out.append({**q, "section": sec["title"]})
        return out

    def in_bank(qid: str) -> bool:
        return qid in bank().questions

    def chapter_options(a: sqlite3.Row, grade: int) -> list[dict[str, Any]]:
        """The chapters of this test's subject for the child's grade: what a question outside the bank can be filed under."""
        return [{"key": c.key, "label": f"Chapter {c.chapter_no}: {c.title}"} for c in bank().chapters.values()
                if c.subject == a["subject"] and c.grade == grade]

    def resolve_chapter(a: sqlite3.Row, grade: int, q: dict[str, Any], stored: str | None) -> str | None:
        """Where a question outside the bank counts in topic mastery: the chapter the parent chose, else the one the library
        question belongs to (map work and diagrams follow the chapters), else none (it still counts in the test score)."""
        valid = {c["key"] for c in chapter_options(a, grade)}
        if stored in valid:
            return stored
        if q.get("chapter_no"):
            key = chapter_key(grade, a["subject"], int(q["chapter_no"]))
            if key in valid:
                return key
        return None

    def submission_of(conn: sqlite3.Connection, assignment_id: int) -> sqlite3.Row | None:
        return conn.execute("SELECT * FROM test_submissions WHERE assignment_id = ?", (assignment_id,)).fetchone()

    def files_of(conn: sqlite3.Connection, submission_id: int) -> list[dict[str, Any]]:
        return [{"id": f["id"], "kind": f["kind"], "file_name": f["file_name"], "mime": f["mime"], "bytes": f["bytes"],
                 "learn_ok": bool(f["learn_ok"]), "uploaded_at": f["uploaded_at"]}
                for f in conn.execute("SELECT * FROM submission_files WHERE submission_id = ? ORDER BY id", (submission_id,))]

    def marks_of(conn: sqlite3.Connection, submission_id: int) -> dict[str, float]:
        return {m["question_id"]: m["awarded"] for m in conn.execute(
            "SELECT question_id, awarded FROM submission_marks WHERE submission_id = ?", (submission_id,))}

    def sub_view(conn: sqlite3.Connection, sub: sqlite3.Row | None, total: float) -> dict[str, Any] | None:
        if sub is None:
            return None
        return {"id": sub["id"], "status": sub["status"], "submitted_by": sub["submitted_by"], "submitted_at": sub["submitted_at"],
                "marked_at": sub["marked_at"], "total_awarded": sub["total_awarded"], "total_marks": total,
                "answer_files": sum(1 for f in files_of(conn, sub["id"]) if f["kind"] == "answers"),
                "note": sub["note"]}

    def own_assignment(conn: sqlite3.Connection, parent: sqlite3.Row, assignment_id: int) -> sqlite3.Row:
        a = conn.execute(ASSIGN + " WHERE a.id = ? AND a.parent_id = ? AND a.status != 'cancelled'", (assignment_id, parent["id"])).fetchone()
        if a is None:
            raise HTTPException(404, "No such test")
        return a

    def child_assignment(conn: sqlite3.Connection, student: sqlite3.Row, assignment_id: int) -> sqlite3.Row:
        a = conn.execute(ASSIGN + " WHERE a.id = ? AND a.student_id = ? AND a.status != 'cancelled'", (assignment_id, student["id"])).fetchone()
        if a is None:
            raise HTTPException(404, "No such test")
        return a

    def ensure_submission(conn: sqlite3.Connection, a: sqlite3.Row, by: str, note: str | None = None) -> tuple[sqlite3.Row, bool]:
        sub = submission_of(conn, a["id"])
        if sub is not None:
            return sub, False
        stamp = db.now()
        cur = conn.execute("INSERT INTO test_submissions (assignment_id, submitted_by, submitted_at, note) VALUES (?, ?, ?, ?)",
                           (a["id"], by, stamp, note))
        if a["status"] == "assigned":  # handing in the answers means the test is done
            conn.execute("UPDATE paper_assignments SET status = 'done', done_at = ? WHERE id = ?", (stamp, a["id"]))
            assignments.clear_notices(conn, a["id"], stamp)
        return conn.execute("SELECT * FROM test_submissions WHERE id = ?", (cur.lastrowid,)).fetchone(), True

    # ---- what a child does -----------------------------------------------------------------------------
    @app.post("/api/tests/{assignment_id}/submit", status_code=201)
    def submit_answers(assignment_id: int, files: list[UploadFile] = File(...), note: str = Form(""),
                       student: sqlite3.Row = Depends(current_child)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            a = child_assignment(conn, student, assignment_id)
            existing = submission_of(conn, assignment_id)
            if existing is not None and existing["status"] == "marked":
                raise HTTPException(409, "This test has already been marked, so you can't add more pages.")
            sub, first = ensure_submission(conn, a, "child", note.strip()[:300] or None)
            keep_files(conn, sub["id"], files, "answers", False)
            if first:
                notify_parent(conn, a["parent_id"], "test_submitted", f"{student['first_name']} handed in answers to a practice test",
                              f"{student['first_name']} added the handwritten answers to “{a['title']}”. Open it, check them against the "
                              "answer key and enter the marks.", assignment_id=assignment_id, link="/parent/study-plans/#tests",
                              link_label="Mark the test")
            paper = paper_of(conn, a)
            return sub_view(conn, submission_of(conn, assignment_id), paper["total_marks"]) or {}

    @app.get("/api/tests/{assignment_id}/submission")
    def my_submission(assignment_id: int, student: sqlite3.Row = Depends(current_child)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            a = child_assignment(conn, student, assignment_id)
            paper = paper_of(conn, a)
            sub = submission_of(conn, assignment_id)
            return {"submission": sub_view(conn, sub, paper["total_marks"]), "title": a["title"], "total_marks": paper["total_marks"],
                    "key_unlocked": sub is not None}

    @app.get("/api/tests/{assignment_id}/answer-key")
    def my_answer_key(assignment_id: int, student: sqlite3.Row = Depends(current_child)) -> Response:
        """The test with its answers and marking points. Only once the child's answers have been handed in."""
        with db.session(settings.db_path) as conn:
            a = child_assignment(conn, student, assignment_id)
            if submission_of(conn, assignment_id) is None:
                raise HTTPException(403, "Hand in your answers first. Then the answer key opens.")
            paper = paper_of(conn, a)
        try:
            data = paper_pdf.render(paper, include_answers=True)
        except paper_pdf.NoFont as exc:
            raise HTTPException(500, str(exc)) from exc
        name = re.sub(r"[^A-Za-z0-9]+", "-", paper["title"]).strip("-").lower() or "test"
        return Response(data, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{name}-answer-key.pdf"', "Cache-Control": "no-store"})

    @app.get("/api/tests/{assignment_id}/result")
    def my_result(assignment_id: int, student: sqlite3.Row = Depends(current_child)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            a = child_assignment(conn, student, assignment_id)
            sub = submission_of(conn, assignment_id)
            if sub is None or sub["status"] != "marked":
                raise HTTPException(404, "This test hasn't been marked yet.")
            return result_of(conn, a, sub)

    def result_of(conn: sqlite3.Connection, a: sqlite3.Row, sub: sqlite3.Row) -> dict[str, Any]:
        paper = paper_of(conn, a)
        marks = marks_of(conn, sub["id"])
        rows: list[dict[str, Any]] = []
        topics: dict[str, list[float]] = {}
        for q in questions_of(paper):
            got = marks.get(q["id"])
            rows.append({"question_id": q["id"], "number": q["number"], "section": q["section"], "max_marks": q["marks"], "awarded": got,
                         "sub_topic": q["sub_topic"]})
            if got is not None and q["sub_topic"]:
                t = topics.setdefault(q["sub_topic"], [0.0, 0.0])
                t[0] += got
                t[1] += q["marks"]
        by_topic = sorted(({"sub_topic": k, "awarded": v[0], "max_marks": v[1], "percent": round(100 * v[0] / v[1]) if v[1] else 0}
                           for k, v in topics.items()), key=lambda t: (t["percent"], t["sub_topic"]))
        total = sum(r["awarded"] or 0 for r in rows)
        return {"assignment_id": a["id"], "title": a["title"], "total_awarded": total, "total_marks": paper["total_marks"],
                "percent": round(100 * total / paper["total_marks"]) if paper["total_marks"] else 0,
                "questions": rows, "weak": [t for t in by_topic if t["percent"] < 60], "strong": [t for t in reversed(by_topic) if t["percent"] >= 80],
                "marked_at": sub["marked_at"]}

    # ---- what a parent does ----------------------------------------------------------------------------
    @app.get("/api/parent/assignments/{assignment_id}/marking")
    def marking(assignment_id: int, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            a = own_assignment(conn, parent, assignment_id)
            paper = paper_of(conn, a)
            sub = submission_of(conn, assignment_id)
            marks = marks_of(conn, sub["id"]) if sub is not None else {}
            child = conn.execute("SELECT grade FROM students WHERE id = ?", (a["student_id"],)).fetchone()
            stored_ch = {m["question_id"]: m["chapter_key"] for m in conn.execute(
                "SELECT question_id, chapter_key FROM submission_marks WHERE submission_id = ?", (sub["id"],))} if sub is not None else {}
            qs = [{"id": q["id"], "number": q["number"], "section": q["section"], "stem": q["stem"], "type": q["type"], "marks": q["marks"],
                   "answer": q["answer"], "rubric": q["rubric"], "options": q["options"], "awarded": marks.get(q["id"]),
                   "sub_topic": q["sub_topic"], "in_bank": in_bank(q["id"]),
                   "chapter_key": None if in_bank(q["id"]) else resolve_chapter(a, child["grade"], q, stored_ch.get(q["id"]))}
                  for q in questions_of(paper)]
            return {"assignment_id": assignment_id, "chapters": chapter_options(a, child["grade"]), "title": a["title"], "child": a["first_name"], "total_marks": paper["total_marks"],
                    "submission": sub_view(conn, sub, paper["total_marks"]), "files": files_of(conn, sub["id"]) if sub else [],
                    "questions": qs, "result": result_of(conn, a, sub) if sub is not None and sub["status"] == "marked" else None}

    @app.post("/api/parent/assignments/{assignment_id}/answer-sheet", status_code=201)
    def parent_adds_sheet(assignment_id: int, files: list[UploadFile] = File(...), parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        """A parent adds the child's pages themselves (a younger child, or the child forgot)."""
        with db.session(settings.db_path) as conn:
            a = own_assignment(conn, parent, assignment_id)
            sub, _ = ensure_submission(conn, a, "parent")
            keep_files(conn, sub["id"], files, "answers", False)
            paper = paper_of(conn, a)
            return sub_view(conn, submission_of(conn, assignment_id), paper["total_marks"]) or {}

    @app.get("/api/parent/submission-files/{file_id}")
    def parent_file(file_id: int, parent: sqlite3.Row = Depends(current_parent)) -> FileResponse:
        with db.session(settings.db_path) as conn:
            f = conn.execute(
                "SELECT f.* FROM submission_files f JOIN test_submissions t ON t.id = f.submission_id"
                " JOIN paper_assignments a ON a.id = t.assignment_id WHERE f.id = ? AND a.parent_id = ?", (file_id, parent["id"])).fetchone()
        if f is None:
            raise HTTPException(404, "No such file")
        path = (folder / f["stored_as"]).resolve()
        if folder.resolve() not in path.parents or not path.exists():
            raise HTTPException(404, "That file is no longer on this computer")
        return FileResponse(path, media_type=f["mime"], filename=f["file_name"], headers={"Cache-Control": "no-store"})

    @app.put("/api/parent/assignments/{assignment_id}/marks")
    def save_marks(assignment_id: int, body: MarksIn, parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        with db.session(settings.db_path) as conn:
            a = own_assignment(conn, parent, assignment_id)
            paper = paper_of(conn, a)
            qs = {q["id"]: q for q in questions_of(paper)}
            seen: set[str] = set()
            for m in body.marks:
                q = qs.get(m.question_id)
                if q is None:
                    raise HTTPException(422, "One of the marks is for a question that isn't in this test.")
                if m.question_id in seen:
                    raise HTTPException(422, f"Question {q['number']} appears twice.")
                seen.add(m.question_id)
                if round(m.awarded * 2) / 2 != m.awarded:
                    raise HTTPException(422, f"Question {q['number']}: marks go up in halves (0, 0.5, 1 ...).")
                if m.awarded > q["marks"]:
                    raise HTTPException(422, f"Question {q['number']} is worth {q['marks']:g} marks.")
            grade = conn.execute("SELECT grade FROM students WHERE id = ?", (a["student_id"],)).fetchone()["grade"]
            valid = {c["key"] for c in chapter_options(a, grade)}
            for m in body.marks:
                if m.chapter_key and m.chapter_key not in valid:
                    raise HTTPException(422, f"Question {qs[m.question_id]['number']}: choose one of this subject's chapters.")
            sub, _ = ensure_submission(conn, a, "parent")
            for m in body.marks:
                q = qs[m.question_id]
                conn.execute(
                    "INSERT INTO submission_marks (submission_id, question_id, number, max_marks, awarded, chapter_key) VALUES (?, ?, ?, ?, ?, ?)"
                    " ON CONFLICT (submission_id, question_id) DO UPDATE SET awarded = excluded.awarded,"
                    " chapter_key = COALESCE(excluded.chapter_key, submission_marks.chapter_key)",
                    (sub["id"], m.question_id, q["number"], q["marks"], m.awarded, None if in_bank(m.question_id) else m.chapter_key))
            have = marks_of(conn, sub["id"])
            if body.finish or sub["status"] == "marked":  # once marked, every change is a re-mark
                missing = [q["number"] for q in qs.values() if q["id"] not in have]
                if missing:
                    raise HTTPException(422, "Enter marks for every question before finishing. Missing: " + ", ".join(f"Q{n}" for n in missing[:12]))
                finish(conn, a, sub, paper, qs, have)
            return marking_result(conn, a, assignment_id, paper)

    def marking_result(conn: sqlite3.Connection, a: sqlite3.Row, assignment_id: int, paper: dict[str, Any]) -> dict[str, Any]:
        sub = submission_of(conn, assignment_id)
        return {"submission": sub_view(conn, sub, paper["total_marks"]), "marks": marks_of(conn, sub["id"]) if sub else {},
                "result": result_of(conn, a, sub) if sub is not None and sub["status"] == "marked" else None}

    def finish(conn: sqlite3.Connection, a: sqlite3.Row, sub: sqlite3.Row, paper: dict[str, Any], qs: dict[str, dict[str, Any]],
               have: dict[str, float]) -> None:
        stamp = db.now()
        total = sum(have.get(qid, 0) for qid in qs)
        round_id = sync_round(conn, a, sub, paper, qs, have)
        student = conn.execute("SELECT * FROM students WHERE id = ?", (a["student_id"],)).fetchone()
        # questions outside the bank count in topic mastery too, under the chapter they belong to and their section's title
        for qid, q in qs.items():
            if in_bank(qid):
                continue
            ch = resolve_chapter(a, student["grade"], q, conn.execute(
                "SELECT chapter_key FROM submission_marks WHERE submission_id = ? AND question_id = ?", (sub["id"], qid)).fetchone()["chapter_key"])
            conn.execute("UPDATE submission_marks SET chapter_key = ?, topic = ? WHERE submission_id = ? AND question_id = ?",
                         (ch, q["section"] if ch else None, sub["id"], qid))
        conn.execute("UPDATE test_submissions SET status = 'marked', marked_at = ?, total_awarded = ?, round_id = ? WHERE id = ?",
                     (stamp, total, round_id, sub["id"]))
        reward = rewards.on_marked_test(conn, student, a["id"], awarded=total, total_marks=paper["total_marks"], questions=len(qs),
                                        today=today(), now=stamp, chapters_live=reward_checks(student, approved_ids(conn)))
        conn.execute("UPDATE notices SET read_at = COALESCE(read_at, ?) WHERE assignment_id = ? AND kind = 'test_marked' AND recipient = 'child'",
                     (stamp, a["id"]))  # a re-mark replaces the earlier message
        pct = round(100 * total / paper["total_marks"]) if paper["total_marks"] else 0
        conn.execute(
            "INSERT INTO notices (recipient, student_id, kind, assignment_id, title, body, created_at) VALUES ('child', ?, 'test_marked', ?, ?, ?, ?)",
            (a["student_id"], a["id"], f"Marked: {a['title']}",
             f"You scored {total:g} out of {paper['total_marks']:g} ({pct}%)."
             + (f" You earned {reward['stars']} star{'s' if reward['stars'] != 1 else ''}!" if reward["stars"] else "")
             + " Open it to see where you did well and what to practise.", stamp))

    def sync_round(conn: sqlite3.Connection, a: sqlite3.Row, sub: sqlite3.Row, paper: dict[str, Any], qs: dict[str, dict[str, Any]],
                   have: dict[str, float]) -> int | None:
        """Record the bank questions of a marked test as one finished round, so progress and topic mastery pick them up."""
        bank_qs = [(qid, q) for qid, q in qs.items() if qid in bank().questions]
        if not bank_qs:
            return None
        first = bank().questions[bank_qs[0][0]]
        keys = list(dict.fromkeys(chapter_key(bank().questions[qid]["grade"], bank().questions[qid]["subject"], bank().questions[qid]["chapter_no"])
                                  for qid, _ in bank_qs))
        scope = json.dumps({"subject": first["subject"], "chapters": keys, "difficulty": "any", "qtype": "all", "count": len(bank_qs),
                            "label": f"{SUBJECT_NAMES.get(first['subject'], first['subject'])} test: {a['title']} (marked by parent)"})
        ids = json.dumps([qid for qid, _ in bank_qs])
        stamp = db.now()
        if sub["round_id"]:
            round_id = sub["round_id"]
            conn.execute("UPDATE rounds SET question_ids = ?, scope = ?, finished_at = ? WHERE id = ?", (ids, scope, stamp, round_id))
            conn.execute("DELETE FROM answers WHERE round_id = ?", (round_id,))
        else:
            cur = conn.execute(
                "INSERT INTO rounds (chapter_key, kind, parent_round_id, question_ids, started_at, finished_at, student_id, scope)"
                " VALUES (?, 'custom', NULL, ?, ?, ?, ?, ?)", (keys[0], ids, sub["submitted_at"], stamp, a["student_id"], scope))
            round_id = cur.lastrowid
        for qid, q in bank_qs:
            right = have.get(qid, 0) >= q["marks"] * HALF_OR_MORE
            conn.execute("INSERT INTO answers (round_id, question_id, chosen, is_correct, answered_at) VALUES (?, ?, 'P', ?, ?)",
                         (round_id, qid, int(right), sub["submitted_at"]))
        return round_id

    @app.post("/api/parent/assignments/{assignment_id}/marked-sheet", status_code=201)
    def marked_sheet(assignment_id: int, files: list[UploadFile] = File(...), learn_ok: bool = Form(False),
                     parent: sqlite3.Row = Depends(current_parent)) -> dict[str, Any]:
        """The sheet with the parent's own marks on it. Kept so grading can be learned in a later phase, only when the parent
        ticks that they allow it."""
        if not learn_ok:
            raise HTTPException(422, {"message": "Tick the box to say OwlMate may learn from this marked sheet.",
                                      "fields": {"learn_ok": "Tick this to upload a marked sheet."}})
        with db.session(settings.db_path) as conn:
            a = own_assignment(conn, parent, assignment_id)
            sub, _ = ensure_submission(conn, a, "parent")
            keep_files(conn, sub["id"], files, "marked", True)
            return {"files": files_of(conn, sub["id"])}
