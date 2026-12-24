"""Load the JSON question bank from data/ and check it against the schema.

Layout: data/grade<N>/<subject>/chNN.json, each file {"meta": {...}, "questions": [...]}.
The app only reads these files; it never changes them.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from collections.abc import Set as AbstractSet
from typing import Any

from jsonschema import Draft7Validator

# Question types the app can grade without AI (principle: deterministic grading first).
PRACTICE_TYPES = frozenset({"mcq", "true_false"})

# A drafted question (for example written by AI) stays hidden from students until a parent approves it.
PENDING_REVIEW = "pending_review"


def content_hash(q: dict[str, Any]) -> str:
    """A fingerprint of the whole question. An approval only counts while this still matches, so
    editing a question's text or answer sends it back for review."""
    return hashlib.sha256(json.dumps(q, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def is_draft(q: dict[str, Any]) -> bool:
    return q.get("source") == PENDING_REVIEW and q["type"] in PRACTICE_TYPES

SUBJECT_NAMES = {
    "social-science": "Social Science",
    "science": "Science",
    "maths": "Maths",
    "english": "English",
    "hindi": "Hindi",
    "sanskrit": "Sanskrit",
}

_CHAPTER_FILE = re.compile(r"^ch(\d+)\.json$")


@dataclass
class Chapter:
    key: str  # e.g. g6-social-science-ch08
    grade: int
    subject: str
    chapter_no: int
    title: str
    source_file: str
    questions: list[dict[str, Any]] = field(default_factory=list)

    def live_questions(self, approved: AbstractSet[str] = frozenset()) -> list[dict[str, Any]]:
        """What students can practise: playable types, and drafts only once approved."""
        return [
            q for q in self.questions
            if q["type"] in PRACTICE_TYPES and (not is_draft(q) or q["id"] in approved)
        ]

    def awaiting_review(self, approved: AbstractSet[str] = frozenset()) -> list[dict[str, Any]]:
        return [q for q in self.questions if is_draft(q) and q["id"] not in approved]

    def summary(self, approved: AbstractSet[str] = frozenset()) -> dict[str, Any]:
        playable_types = sum(1 for q in self.questions if q["type"] in PRACTICE_TYPES)
        later = len(self.questions) - playable_types
        return {
            "key": self.key,
            "grade": self.grade,
            "subject": self.subject,
            "subject_name": SUBJECT_NAMES.get(self.subject, self.subject),
            "chapter_no": self.chapter_no,
            "title": self.title,
            "practice_count": len(self.live_questions(approved)),
            "later_count": later,
            "pending_count": len(self.awaiting_review(approved)),
        }


@dataclass
class QuestionBank:
    chapters: dict[str, Chapter]
    questions: dict[str, dict[str, Any]]
    problems: list[str]  # files or questions that were skipped, with the reason
    hashes: dict[str, str] = field(default_factory=dict)  # question id -> content_hash

    def chapter(self, key: str) -> Chapter | None:
        return self.chapters.get(key)


def chapter_key(grade: int, subject: str, chapter_no: int) -> str:
    return f"g{grade}-{subject}-ch{chapter_no:02d}"


def public_question(q: dict[str, Any]) -> dict[str, Any]:
    """What the student sees before answering: no answer key, no explanation."""
    return {
        "id": q["id"],
        "type": q["type"],
        "stem": q["stem"],
        "options": q.get("options", []),
        "sub_topic": q["sub_topic"],
        "difficulty": q["difficulty"],
        "marks": q["marks"],
    }


def _check_practice_question(q: dict[str, Any]) -> str | None:
    """Rules the schema can't express that grading relies on."""
    if q["type"] not in PRACTICE_TYPES:
        return None
    options = q.get("options") or []
    keys = [o["key"] for o in options]
    if len(options) < 2:
        return "needs at least 2 options"
    if len(set(keys)) != len(keys):
        return "has duplicate option keys"
    if not isinstance(q["correct_answer"], str) or q["correct_answer"] not in keys:
        return f"correct_answer {q['correct_answer']!r} is not one of the option keys {keys}"
    return None


def load_bank(data_dir: Path, schema_path: Path) -> QuestionBank:
    validator = Draft7Validator(json.loads(schema_path.read_text(encoding="utf-8")))
    chapters: dict[str, Chapter] = {}
    questions: dict[str, dict[str, Any]] = {}
    hashes: dict[str, str] = {}
    problems: list[str] = []

    for path in sorted(data_dir.glob("grade*/*/ch*.json")):
        rel = str(path.relative_to(data_dir))
        if not _CHAPTER_FILE.match(path.name):
            continue
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            problems.append(f"{rel}: can't read: {exc}")
            continue
        if not isinstance(doc, dict) or not isinstance(doc.get("questions"), list):
            problems.append(f"{rel}: expected an object with a 'questions' list")
            continue

        meta = doc.get("meta") or {}
        for i, q in enumerate(doc["questions"]):
            where = f"{rel} question {i + 1}"
            errors = sorted(validator.iter_errors(q), key=lambda e: list(e.path))
            if errors:
                qid = q.get("id", "?") if isinstance(q, dict) else "?"
                problems.append(f"{where} ({qid}): {errors[0].message}")
                continue
            extra = _check_practice_question(q)
            if extra:
                problems.append(f"{where} ({q['id']}): {extra}")
                continue
            if q["id"] in questions:
                problems.append(f"{where}: duplicate id {q['id']}")
                continue

            key = chapter_key(q["grade"], q["subject"], q["chapter_no"])
            ch = chapters.get(key)
            if ch is None:
                ch = Chapter(
                    key=key,
                    grade=q["grade"],
                    subject=q["subject"],
                    chapter_no=q["chapter_no"],
                    title=q.get("chapter_title") or meta.get("chapter_title") or f"Chapter {q['chapter_no']}",
                    source_file=rel,
                )
                chapters[key] = ch
            ch.questions.append(q)
            questions[q["id"]] = q
            hashes[q["id"]] = content_hash(q)

        declared = meta.get("total_questions")
        if isinstance(declared, int) and declared != len(doc["questions"]):
            problems.append(
                f"{rel}: meta.total_questions is {declared} but the file has {len(doc['questions'])}"
            )

    ordered = dict(
        sorted(chapters.items(), key=lambda kv: (kv[1].grade, kv[1].subject, kv[1].chapter_no))
    )
    return QuestionBank(chapters=ordered, questions=questions, problems=problems, hashes=hashes)
