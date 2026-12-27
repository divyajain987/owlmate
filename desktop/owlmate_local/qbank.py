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
OBJECTIVE_TYPES = frozenset({"mcq", "true_false"})
# Written answers are not marked by the app: the student writes, then sees the model answer and the
# marking points and marks themself (AI marking comes in Phase 3).
WRITTEN_TYPES = frozenset({"short", "long", "fill_blank"})
PRACTICE_TYPES = OBJECTIVE_TYPES | WRITTEN_TYPES

# What a student picks to practise: objective (multiple choice and true/false), short answer, long answer,
# or all of them. A written question is a long answer when it is a long question or is worth 3 marks or more;
# otherwise (short answers and fill in the blank worth 1 or 2 marks) it is a short answer.
QTYPE_GROUPS = ("objective", "short", "long")
QTYPE_CHOICES = ("all", *QTYPE_GROUPS)
LONG_ANSWER_MARKS = 3
DEFAULT_BOARD = "CBSE"
BOARDS = ("CBSE", "ICSE", "STATE", "OTHER")


def question_group(q: dict[str, Any]) -> str:
    """objective, short or long: what the student picks in Practice."""
    if q["type"] in OBJECTIVE_TYPES:
        return "objective"
    if q["type"] == "long" or (q.get("marks") or 0) >= LONG_ANSWER_MARKS:
        return "long"
    return "short"

# A drafted question (for example written by AI) stays hidden from students until a parent approves it.
PENDING_REVIEW = "pending_review"


class Approved(set):
    """The ids of approved drafts, as `live_questions` wants them. It can also carry `withheld`: questions
    the owner has taken out of practice, which are left out even though they are otherwise live."""

    withheld: frozenset[str] = frozenset()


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

    def live_questions(
        self, approved: AbstractSet[str] = frozenset(), board: str | None = None, qtype: str = "all"
    ) -> list[dict[str, Any]]:
        """What students can practise: playable types, and drafts only once approved. With a board, only
        that board's questions (a question with no board is CBSE); with a type group, only that group."""
        withheld = getattr(approved, "withheld", frozenset())
        return [
            q for q in self.questions
            if q["type"] in PRACTICE_TYPES and (qtype == "all" or question_group(q) == qtype)
            and (not is_draft(q) or q["id"] in approved) and q["id"] not in withheld
            and (board is None or q.get("board", DEFAULT_BOARD) == board)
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
    skills: dict[str, dict[str, Any]] = field(default_factory=dict)  # skill id -> skill (from skills.json)
    skill_maps: list[dict[str, Any]] = field(default_factory=list)  # the loaded skills.json documents

    def chapter(self, key: str) -> Chapter | None:
        return self.chapters.get(key)

    def skill_coverage(self, subject: str, grade: int = 6) -> list[dict[str, Any]]:
        """For each skill: the target and how many live questions exist, by difficulty."""
        rows: list[dict[str, Any]] = []
        for doc in self.skill_maps:
            if doc["subject"] != subject or doc["grade"] != grade:
                continue
            mix = doc["difficulty_mix"]
            for ch in doc["chapters"]:
                for sk in ch["skills"]:
                    have = {"easy": 0, "medium": 0, "hard": 0}
                    for q in self.questions.values():
                        if q.get("skill_id") == sk["id"] and not is_draft(q):
                            have[q["difficulty"]] += 1
                    want = {d: round(sk["target"] * mix[d]) for d in have}
                    rows.append({
                        "skill_id": sk["id"], "name": sk["name"], "chapter_no": ch["chapter_no"],
                        "target": sk["target"], "have": have, "want": want,
                    })
        return rows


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
    if q["type"] in WRITTEN_TYPES:
        answer = q.get("correct_answer")
        if not isinstance(answer, str) or not answer.strip():
            return "needs a model answer in correct_answer"
        return None
    if q["type"] not in OBJECTIVE_TYPES:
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


_SKILL_PREFIX = re.compile(r"^g(\d+)-[a-z]+-ch(\d+)-s\d+$")


def _load_skill_maps(
    data_dir: Path, schema_path: Path, problems: list[str]
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    """Read every data/grade*/<subject>/skills.json and check it, including the links between skills."""
    skills_schema = schema_path.parent / "skills.schema.json"
    paths = sorted(data_dir.glob("grade*/*/skills.json"))
    if not paths:
        return {}, []
    if not skills_schema.exists():
        problems.append(f"{skills_schema.name} is missing, so no skill map was loaded")
        return {}, []
    validator = Draft7Validator(json.loads(skills_schema.read_text(encoding="utf-8")))
    skills: dict[str, dict[str, Any]] = {}
    maps: list[dict[str, Any]] = []
    for path in paths:
        rel = str(path.relative_to(data_dir))
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            problems.append(f"{rel}: can't read: {exc}")
            continue
        errors = sorted(validator.iter_errors(doc), key=lambda e: list(e.path))
        if errors:
            where = "/".join(str(x) for x in errors[0].path) or "top level"
            problems.append(f"{rel}: {where}: {errors[0].message}")
            continue
        mix = doc["difficulty_mix"]
        if abs(sum(mix.values()) - 1) > 0.001:
            problems.append(f"{rel}: difficulty_mix adds up to {sum(mix.values()):g}, not 1")
            continue
        found: dict[str, dict[str, Any]] = {}
        bad: str | None = None
        for ch in doc["chapters"]:
            for sk in ch["skills"]:
                m = _SKILL_PREFIX.match(sk["id"])
                if not m or int(m.group(1)) != doc["grade"] or int(m.group(2)) != ch["chapter_no"]:
                    bad = f"skill {sk['id']} does not belong to grade {doc['grade']} chapter {ch['chapter_no']}"
                elif sk["id"] in found or sk["id"] in skills:
                    bad = f"duplicate skill id {sk['id']}"
                else:
                    ids = [x["id"] for x in sk["misconceptions"]]
                    if len(set(ids)) != len(ids):
                        bad = f"skill {sk['id']} lists a misconception twice"
                if bad:
                    break
                found[sk["id"]] = {**sk, "chapter_no": ch["chapter_no"], "subject": doc["subject"],
                                   "grade": doc["grade"]}
            if bad:
                break
        if not bad:
            for sk in found.values():
                for pre in sk["prerequisites"]:
                    if pre not in found:
                        bad = f"skill {sk['id']} needs unknown skill {pre}"
                    elif pre == sk["id"]:
                        bad = f"skill {sk['id']} needs itself"
        if not bad:
            bad = _prerequisite_cycle(found)
        if bad:
            problems.append(f"{rel}: {bad}")
            continue
        skills.update(found)
        maps.append(doc)
    return skills, maps


def _prerequisite_cycle(found: dict[str, dict[str, Any]]) -> str | None:
    state: dict[str, int] = {}  # 1 = in progress, 2 = done

    def visit(sid: str) -> bool:
        if state.get(sid) == 2:
            return False
        if state.get(sid) == 1:
            return True
        state[sid] = 1
        if any(visit(p) for p in found[sid]["prerequisites"]):
            return True
        state[sid] = 2
        return False

    for sid in found:
        if visit(sid):
            return f"skill {sid} is part of a prerequisite loop"
    return None


def _check_skill_link(q: dict[str, Any], skills: dict[str, dict[str, Any]]) -> str | None:
    """A question's skill_id and its options' misconception ids must point at real entries."""
    sid = q.get("skill_id")
    tagged = [o for o in q.get("options", []) if "misconception" in o]
    if sid is None:
        return "an option has a misconception but the question has no skill_id" if tagged else None
    sk = skills.get(sid)
    if sk is None:
        return f"skill_id {sid} is not in any skills.json"
    if sk["subject"] != q["subject"] or sk["grade"] != q["grade"] or sk["chapter_no"] != q["chapter_no"]:
        return f"skill_id {sid} belongs to a different chapter"
    allowed = {m["id"] for m in sk["misconceptions"]}
    for o in tagged:
        if o["key"] == q["correct_answer"]:
            return f"option {o['key']} is the correct answer but is tagged with a misconception"
        if o["misconception"] not in allowed:
            return f"option {o['key']} uses misconception {o['misconception']}, which {sid} does not list"
    return None


def load_bank(data_dir: Path, schema_path: Path, extra_dir: Path | None = None) -> QuestionBank:
    """Read data/ and, if given, a second folder of the same layout (the owner's approved questions from
    uploaded papers). Questions from both are merged into the same chapters."""
    validator = Draft7Validator(json.loads(schema_path.read_text(encoding="utf-8")))
    chapters: dict[str, Chapter] = {}
    questions: dict[str, dict[str, Any]] = {}
    hashes: dict[str, str] = {}
    problems: list[str] = []
    skills, skill_maps = _load_skill_maps(data_dir, schema_path, problems)

    files = [(data_dir, p) for p in sorted(data_dir.glob("grade*/*/ch*.json"))]
    if extra_dir is not None and extra_dir.is_dir():
        files += [(extra_dir, p) for p in sorted(extra_dir.glob("grade*/*/ch*.json"))]
    for root, path in files:
        rel = str(path.relative_to(root)) if root is data_dir else f"knowledge/{path.relative_to(root)}"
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
            extra = _check_practice_question(q) or _check_skill_link(q, skills)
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
            hashes[q["id"]] = content_hash(q)  # before the board default below, so old approvals still match
            q.setdefault("board", DEFAULT_BOARD)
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
    return QuestionBank(
        chapters=ordered, questions=questions, problems=problems, hashes=hashes,
        skills=skills, skill_maps=skill_maps,
    )
