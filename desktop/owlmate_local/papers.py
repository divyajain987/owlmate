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

from . import paper_library as library
from .qbank import QTYPE_GROUPS, SUBJECT_NAMES, Chapter, QuestionBank, question_group

LEVELS = ("easy", "medium", "hard")
SECTION_TITLES = {
    "objective": "Objective questions (multiple choice and true or false)",
    "short": "Short answer questions",
    "long": "Long answer questions",
}
DEFAULT_MIX = {"easy": 40, "medium": 40, "hard": 20}
PASSAGE_STEMS = {"english": "Read the passage carefully and answer the questions that follow.",
                 "hindi": "गद्यांश को ध्यानपूर्वक पढ़िए और नीचे दिए गए प्रश्नों के उत्तर लिखिए।",
                 "sanskrit": "अधोलिखितं गद्यांशं पठित्वा प्रश्नानाम् उत्तराणि लिखत।"}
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
    avoid: set[str], rng: random.Random, subject: str = "", chapter_nos: frozenset[int] | set[int] = frozenset(),
) -> tuple[list[dict[str, Any]], list[str]]:
    """The layout (what goes in each section) and warnings for a test. A section is questions from the bank, or a task
    from the library (a passage, a writing task, map work, a diagram), or the parent's own typed questions."""
    layout: list[dict[str, Any]] = []
    warnings: list[str] = []
    taken: set[str] = set()
    for s in sections:
        kind = s.get("kind", "bank")
        title = (s.get("title") or "").strip()
        if kind == "own":
            items = [{"stem": t.strip()} for t in s.get("text", []) if t.strip()]
            if items:
                layout.append({"kind": "own", "title": title, "marks_each": s["marks_each"], "items": items, "ids": []})
            continue
        want = s["count"]
        if want <= 0:
            continue
        if kind == "bank":
            group = s["group"]
            pool = [q for q in pool_by_group.get(group, []) if q["id"] not in taken]
            themes = [t for t in s.get("themes", []) if t]
            only_in = set(s.get("chapters") or [])
            if themes or only_in:  # an exam-style section asks for certain themes or chapters (grammar, lessons...): those first, then any others
                themed = [q for q in pool if (not only_in or q["chapter_no"] in only_in) and (not themes or any(t in q["sub_topic"] for t in themes))]
                picked, info = pick_section(themed, want, mix, s["marks_each"], avoid, rng)
                if len(picked) < want:
                    rest = [q for q in pool if q["id"] not in {p["id"] for p in picked}]
                    more, info2 = pick_section(rest, want - len(picked), mix, s["marks_each"], avoid, rng)
                    warnings.append(f"Only {len(picked)} of {want} questions of the kind for '{title or group}' were found in these chapters; "
                                    f"{len(more)} other question{'s' if len(more) != 1 else ''} filled the section.")
                    picked += more
                    info = {"found": len(picked), "repeated": info["repeated"] + info2["repeated"]}
            else:
                picked, info = pick_section(pool, want, mix, s["marks_each"], avoid, rng)
            taken |= {q["id"] for q in picked}
            name = {"objective": "objective question", "short": "short answer question", "long": "long answer question"}[group]
            found, repeated = info["found"], info["repeated"]
            layout.append({"kind": "bank", "group": group, "title": title, "marks_each": s["marks_each"], "ids": [q["id"] for q in picked]})
        else:
            name = {"passage": "unseen passage", "writing": "writing task", "map": "map work task", "diagram": "diagram task"}[kind]
            cands = [c for c in library.candidates(kind, subject, set(chapter_nos), s.get("topic", "")) if c["id"] not in taken]
            rng.shuffle(cands)
            fresh = [c for c in cands if c["id"] not in avoid]
            older = [c for c in cands if c["id"] in avoid]
            picked_e = fresh[:want]
            repeated = 0
            if len(picked_e) < want:
                repeated = len(older[: want - len(picked_e)])
                picked_e += older[: want - len(picked_e)]
            taken |= {c["id"] for c in picked_e}
            found = len(picked_e)
            layout.append({"kind": kind, "title": title, "marks_each": s["marks_each"], "topic": s.get("topic", ""),
                           "ids": [c["id"] for c in picked_e]})
        if found < want:
            warnings.append(f"Only {found} {name}{'s' if found != 1 else ''} could be found for these chapters (you asked for {want}).")
        if repeated:
            warnings.append(f"{repeated} {name}{'s' if repeated != 1 else ''} had to be used again from an earlier test for this child: "
                            "there were not enough new ones.")
    return layout, warnings


def pool_for(bank: QuestionBank, approved: Any, chapters: list[Chapter], board: str) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {g: [] for g in QTYPE_GROUPS}
    for ch in chapters:
        for q in ch.live_questions(approved, board):
            out[question_group(q)].append(q)
    return out


def _bank_question(q: dict[str, Any], number: int) -> dict[str, Any]:
    return {
        "id": q["id"], "number": number, "type": q["type"], "stem": q["stem"], "options": q.get("options", []),
        "marks": q["marks"], "difficulty": q["difficulty"], "chapter_no": q["chapter_no"], "sub_topic": q["sub_topic"],
        "answer": q["correct_answer"], "rubric": q.get("marking_rubric") or [], "explanation": q["explanation"],
    }


def _library_question(entry: dict[str, Any], sec: dict[str, Any], number: int) -> dict[str, Any]:
    kind = entry["kind"]
    marks = float(sec["marks_each"])
    base = {"id": entry["id"], "number": number, "type": kind, "options": [], "difficulty": "", "chapter_no": entry.get("chapter_no"),
            "sub_topic": "", "explanation": "", "answer": "", "rubric": []}
    if kind == "passage":
        parts = [{"label": f"({'abcdefgh'[i]})", **p} for i, p in enumerate(entry["parts"])]
        return {**base, "stem": PASSAGE_STEMS.get(entry["id"].split(":")[1], PASSAGE_STEMS["english"]), "passage": entry["text"],
                "passage_title": entry.get("title", ""), "parts": parts, "marks": sum(p["marks"] for p in parts)}
    if kind == "writing":
        return {**base, "stem": entry["stem"], "marks": marks, "lines": entry["lines"],
                "answer": "Marking guide: there is no single right answer. Mark the points below.",
                "rubric": library.rubric(entry["points"], marks)}
    return {**base, "stem": entry["stem"], "marks": marks, "box": entry["box"], "answer": entry["answer"],
            "rubric": library.rubric(entry["points"], marks)}


def assemble(bank: QuestionBank, layout: list[dict[str, Any]], head: dict[str, Any]) -> dict[str, Any]:
    """The test as data (numbered questions, marks, answer key), from what was stored. Anything gone from the bank or the
    library is skipped."""
    sections = []
    number = 0
    total = 0.0
    letters = "ABCDEFGHIJKL"
    for sec in layout:
        kind = sec.get("kind", "bank")  # a test stored before sections had kinds is all bank questions
        questions: list[dict[str, Any]] = []
        if kind == "bank":
            for qid in sec["ids"]:
                q = bank.questions.get(qid)
                if q is not None:
                    number += 1
                    questions.append(_bank_question(q, number))
            default_title = SECTION_TITLES[sec["group"]]
            group = sec["group"]
        elif kind == "own":
            for item in sec.get("items", []):
                number += 1
                marks = float(sec["marks_each"])
                questions.append({"id": f"own:{number}", "number": number, "type": "own", "stem": item["stem"], "options": [],
                                  "marks": marks, "difficulty": "", "chapter_no": None, "sub_topic": "", "answer": "", "rubric": [],
                                  "explanation": "", "lines": max(2, min(int(marks * 2), 8))})
            default_title = library.KINDS["own"]["title"]
            group = "own"
        else:
            for eid in sec["ids"]:
                entry = library.get(eid)
                if entry is not None:
                    number += 1
                    questions.append(_library_question(entry, sec, number))
            default_title = library.WRITING_TOPICS.get(sec.get("topic", ""), library.KINDS[kind]["title"]) if kind == "writing" else library.KINDS[kind]["title"]
            group = kind
        if questions:
            total += sum(q["marks"] for q in questions)
            sections.append({
                "name": f"Section {letters[len(sections)]}", "group": group, "kind": kind, "title": (sec.get("title") or "").strip() or default_title,
                "marks": round(sum(q["marks"] for q in questions), 1), "questions": questions,
            })
    return {**head, "total_marks": round(total, 1), "question_count": number, "sections": sections}
