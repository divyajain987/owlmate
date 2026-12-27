"""The paper generator: pick questions from the question bank for a practice paper, and lay them out.

A paper is made for one child (so it follows their grade and board), for one subject and some chapters. It has
sections (objective, short answer, long answer), each with a number of questions. Questions are picked to:
- follow the chosen mix of easy, medium and hard,
- spread across the chosen chapters,
- never repeat inside a paper, and avoid questions from earlier papers made for the same child (they are used again
  only when there are not enough others, and the parent is told),
- prefer questions worth the marks asked for in that section.
Everything here is a plain function of the bank, so the same stored question ids always give the same paper.
"""

from __future__ import annotations

import random
from collections import defaultdict
from typing import Any

from .qbank import QTYPE_GROUPS, SUBJECT_NAMES, Chapter, QuestionBank, question_group

LEVELS = ("easy", "medium", "hard")
SECTION_TITLES = {
    "objective": "Objective questions (multiple choice and true or false)",
    "short": "Short answer questions",
    "long": "Long answer questions",
}
DEFAULT_MIX = {"easy": 40, "medium": 40, "hard": 20}
MAX_QUESTIONS = 80


def quotas(n: int, mix: dict[str, int]) -> dict[str, int]:
    """How many of n questions at each level, by the mix (largest remainder, so the parts add up to n)."""
    total = sum(max(mix.get(level, 0), 0) for level in LEVELS) or 1
    raw = {level: n * max(mix.get(level, 0), 0) / total for level in LEVELS}
    out = {level: int(raw[level]) for level in LEVELS}
    for level in sorted(LEVELS, key=lambda lv: raw[lv] - out[lv], reverse=True)[: n - sum(out.values())]:
        out[level] += 1
    return out


def pick_section(
    pool: list[dict[str, Any]], n: int, mix: dict[str, int], marks_each: float, avoid: set[str], rng: random.Random,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """n questions from the pool. Returns them (easy to hard) and counts of what could not be avoided or found."""
    fresh = [q for q in pool if q["id"] not in avoid]
    chosen: list[dict[str, Any]] = []
    used: dict[int, int] = defaultdict(int)  # per chapter, to spread them

    def take(candidates: list[dict[str, Any]], want: int) -> None:
        # worth the asked marks first, then the nearest; chapters used least first; random within that
        order = sorted(candidates, key=lambda q: (abs(q["marks"] - marks_each), rng.random()))
        position = {q["id"]: i for i, q in enumerate(order)}
        for _ in range(want):
            have = {c["id"] for c in chosen}
            rest = [q for q in order if q["id"] not in have]
            if not rest:
                return
            best = min(rest, key=lambda q: (abs(q["marks"] - marks_each) > 0, used[q["chapter_no"]], position[q["id"]]))
            chosen.append(best)
            used[best["chapter_no"]] += 1

    for level, want in quotas(n, mix).items():
        take([q for q in fresh if q["difficulty"] == level], want)
    # a level that ran short is filled from the nearest levels, then from anything fresh
    if len(chosen) < n:
        for level in ("medium", "easy", "hard"):
            take([q for q in fresh if q["difficulty"] == level and q["id"] not in {c["id"] for c in chosen}], n - len(chosen))
    repeated = 0
    if len(chosen) < n:  # not enough that are new to this child: reuse earlier ones, and say so
        older = [q for q in pool if q["id"] in avoid and q["id"] not in {c["id"] for c in chosen}]
        before = len(chosen)
        take(older, n - len(chosen))
        repeated = len(chosen) - before
    chosen.sort(key=lambda q: (LEVELS.index(q["difficulty"]), q["chapter_no"], q["id"]))
    return chosen, {"found": len(chosen), "repeated": repeated}


def choose(
    pool_by_group: dict[str, list[dict[str, Any]]], sections: list[dict[str, Any]], mix: dict[str, int],
    avoid: set[str], rng: random.Random,
) -> tuple[list[dict[str, Any]], list[str]]:
    """The layout (ids per section) and warnings for a paper."""
    layout: list[dict[str, Any]] = []
    warnings: list[str] = []
    taken: set[str] = set()
    for s in sections:
        group, want = s["group"], s["count"]
        if want <= 0:
            continue
        pool = [q for q in pool_by_group.get(group, []) if q["id"] not in taken]
        picked, info = pick_section(pool, want, mix, s["marks_each"], avoid, rng)
        taken |= {q["id"] for q in picked}
        name = {"objective": "objective", "short": "short answer", "long": "long answer"}[group]
        if info["found"] < want:
            warnings.append(f"Only {info['found']} {name} question{'s' if info['found'] != 1 else ''} could be found for these chapters"
                            f" (you asked for {want}).")
        if info["repeated"]:
            warnings.append(f"{info['repeated']} {name} question{'s' if info['repeated'] != 1 else ''} had to be used again from an "
                            "earlier paper for this child: there were not enough new ones.")
        layout.append({"group": group, "marks_each": s["marks_each"], "ids": [q["id"] for q in picked]})
    return layout, warnings


def pool_for(bank: QuestionBank, approved: Any, chapters: list[Chapter], board: str) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {g: [] for g in QTYPE_GROUPS}
    for ch in chapters:
        for q in ch.live_questions(approved, board):
            out[question_group(q)].append(q)
    return out


def assemble(bank: QuestionBank, layout: list[dict[str, Any]], head: dict[str, Any]) -> dict[str, Any]:
    """The paper as data (numbered questions, marks, answer key), from stored ids. Questions gone from the bank are skipped."""
    sections = []
    number = 0
    total = 0.0
    letters = "ABCDEFGH"
    for i, sec in enumerate(layout):
        questions = []
        for qid in sec["ids"]:
            q = bank.questions.get(qid)
            if q is None:
                continue
            number += 1
            total += q["marks"]
            questions.append({
                "id": q["id"], "number": number, "type": q["type"], "stem": q["stem"], "options": q.get("options", []),
                "marks": q["marks"], "difficulty": q["difficulty"], "chapter_no": q["chapter_no"], "sub_topic": q["sub_topic"],
                "answer": q["correct_answer"], "rubric": q.get("marking_rubric") or [], "explanation": q["explanation"],
            })
        if questions:
            sections.append({
                "name": f"Section {letters[len(sections)]}", "group": sec["group"], "title": SECTION_TITLES[sec["group"]],
                "marks": sum(q["marks"] for q in questions), "questions": questions,
            })
    return {**head, "total_marks": round(total, 1), "question_count": number, "sections": sections}
