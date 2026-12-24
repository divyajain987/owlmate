"""Load the JSON question bank from data/ and check it against the schema.

Layout: data/grade<N>/<subject>/chNN.json, each file {"meta": {...}, "questions": [...]}.
The app only reads these files; it never changes them.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jsonschema import Draft7Validator

# Question types the app can grade without AI (principle: deterministic grading first).
PRACTICE_TYPES = frozenset({"mcq", "true_false"})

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

    @property
    def practice_questions(self) -> list[dict[str, Any]]:
        return [q for q in self.questions if q["type"] in PRACTICE_TYPES]

    def summary(self) -> dict[str, Any]:
        later = len(self.questions) - len(self.practice_questions)
        return {
            "key": self.key,
            "grade": self.grade,
            "subject": self.subject,
            "subject_name": SUBJECT_NAMES.get(self.subject, self.subject),
            "chapter_no": self.chapter_no,
            "title": self.title,
            "practice_count": len(self.practice_questions),
            "later_count": later,
        }


@dataclass
class QuestionBank:
    chapters: dict[str, Chapter]
    questions: dict[str, dict[str, Any]]
    problems: list[str]  # files or questions that were skipped, with the reason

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

        declared = meta.get("total_questions")
        if isinstance(declared, int) and declared != len(doc["questions"]):
            problems.append(
                f"{rel}: meta.total_questions is {declared} but the file has {len(doc['questions'])}"
            )

    ordered = dict(
        sorted(chapters.items(), key=lambda kv: (kv[1].grade, kv[1].subject, kv[1].chapter_no))
    )
    return QuestionBank(chapters=ordered, questions=questions, problems=problems)
