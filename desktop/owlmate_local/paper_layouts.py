"""Exam-style layouts for a practice paper: the 25-mark cyclic test and the 80-mark term or semester exam, for every subject.

The uploaded school papers come in these two kinds. Their shape was measured from the questions read out of them: the share
of marks that went to objective, short and long answers in each subject, and the themes of the language papers (reading,
grammar, writing, literature). A layout is an ordered list of sections. A section is questions from the bank (picked by
type, and by theme when `themes` are given), or a passage or writing task from the library.

A layout is only a starting point: the parent can change every section before making the paper.
"""

from __future__ import annotations

from typing import Any

# marks of one library passage (its parts add up to this), by subject; a passage section's marks follow it
PASSAGE_MARKS = {"english": 5, "hindi": 8, "sanskrit": 4}

KINDS = {"cyclic": {"name": "Cyclic test", "total": 25, "duration": "1 hour"},
         "term": {"name": "Term / semester exam", "total": 80, "duration": "3 hours"}}
MIX = {"cyclic": {"easy": 35, "medium": 50, "hard": 15}, "term": {"easy": 30, "medium": 50, "hard": 20}}

ENGLISH_GRAMMAR = ["Modals", "Editing", "Prepositions", "Active and passive", "Articles", "Tenses", "Conjunctions", "Question tags",
                   "Direct and indirect", "Subject-verb", "Punctuation", "Determiners", "Adverbs", "Hyphens", "Commas", "Past tense",
                   "Present tenses", "Sentence order", "Demonstratives", "Interrogative", "Questions"]
ENGLISH_LITERATURE = ["Poetry", "Story", "Literature", "Habits", "Tiger", "Giant", "Slurp", "Eagle", "Matilda", "Island"]
HINDI_GRAMMAR = ["विलोम", "पर्यायवाची", "मुहावरे", "अनेक शब्दों के लिए एक शब्द", "श्रुतिसम", "तद्भव", "वर्ण", "संज्ञा", "सर्वनाम",
                 "विशेषण", "क्रिया", "काल", "लिंग", "वचन", "वर्तनी", "अनेकार्थी", "उपसर्ग", "प्रत्यय", "लोकोक्ति"]
HINDI_LITERATURE = ["काव्यांश", "शब्दार्थ", "भाषा और साहित्य", "कविता-बोध", "प्रश्नोत्तर", "बाल रामकथा", "भाव-बोध"]
HINDI_GRAMMAR_CHAPTERS = [14, 15, 16, 17, 18, 19, 20, 21, 24, 25, 26, 27, 28, 29, 30, 31]
HINDI_LESSON_CHAPTERS = [*range(1, 14), 23]
SANSKRIT_GRAMMAR = ["शब्दरूप", "धातुरूप", "कर्ता", "क्रियापद", "सर्वनाम", "अव्यय", "काल-परिवर्तन", "वाक्य-वचन", "संख्या", "उपसर्ग"]
SANSKRIT_READING = ["श्लोक", "गद्यांश", "कथा-पूर्ति", "हिन्दी अर्थ"]


def _s(kind: str, title: str, count: int, marks_each: float = 1, group: str | None = None, themes: list[str] | None = None,
       topic: str = "", chapters: list[int] | None = None) -> dict[str, Any]:
    return {"kind": kind, "group": group if kind == "bank" else None, "title": title, "count": count, "marks_each": marks_each,
            "themes": themes or [], "topic": topic, "chapters": chapters or []}


def _bank(group: str, title: str, count: int, marks_each: float = 1, themes: list[str] | None = None,
          chapters: list[int] | None = None) -> dict[str, Any]:
    return _s("bank", title, count, marks_each, group, themes, chapters=chapters)


SECTIONS: dict[str, dict[str, list[dict[str, Any]]]] = {
    "maths": {
        "cyclic": [_bank("objective", "Section A: Multiple choice", 3), _bank("short", "Section B: Short answer", 8, 2),
                   _bank("long", "Section C: Long answer", 2, 3)],
        "term": [_bank("objective", "Section A: Multiple choice", 10), _bank("short", "Section B: Very short answer", 12, 1),
                 _bank("short", "Section C: Short answer", 20, 2), _bank("long", "Section D: Long answer", 6, 3)],
    },
    "science": {
        "cyclic": [_bank("objective", "Section A: Multiple choice", 3), _bank("short", "Section B: Very short answer", 6, 1),
                   _bank("short", "Section C: Short answer", 5, 2), _bank("long", "Section D: Long answer", 2, 3)],
        "term": [_bank("objective", "Section A: Multiple choice", 10), _bank("short", "Section B: Very short answer", 20, 1),
                 _bank("short", "Section C: Short answer", 16, 2), _bank("long", "Section D: Long answer", 6, 3)],
    },
    "social-science": {
        "cyclic": [_bank("short", "Section A: Very short answer", 7, 1), _bank("short", "Section B: Short answer", 6, 2),
                   _bank("long", "Section C: Long answer", 2, 3)],
        "term": [_bank("short", "Section A: Very short answer", 19, 1), _bank("short", "Section B: Short answer", 20, 2),
                 _bank("long", "Section C: Long answer", 7, 3)],
    },
    "english": {
        "cyclic": [_s("passage", "Section A: Reading", 1), _bank("short", "Section B: Grammar", 8, 1, ENGLISH_GRAMMAR),
                   _s("writing", "Section C: Writing", 1, 6), _bank("short", "Section D: Literature", 3, 2, ENGLISH_LITERATURE)],
        "term": [_s("passage", "Section A: Reading", 3), _bank("short", "Section B: Grammar", 20, 1, ENGLISH_GRAMMAR),
                 _s("writing", "Section C: Writing", 3, 7), _bank("short", "Section D: Literature", 12, 2, ENGLISH_LITERATURE)],
    },
    "hindi": {
        # Hindi grammar and lesson questions are written: no multiple choice. Grammar is chapters 14 to 21 and 24 to 31 (every grammar
        # topic is its own chapter); lesson and poem questions are chapters 1 to 13 and 23, each worth 1 mark with a one-sentence answer.
        "cyclic": [_s("passage", "खंड क: पठन (अपठित गद्यांश)", 1), _bank("short", "खंड ख: व्याकरण", 7, 1, chapters=HINDI_GRAMMAR_CHAPTERS),
                   _s("writing", "खंड ग: लेखन", 1, 5), _bank("short", "खंड घ: पाठ्यपुस्तक (गद्य और पद्य)", 5, 1, chapters=HINDI_LESSON_CHAPTERS)],
        "term": [_s("passage", "खंड क: पठन (अपठित गद्यांश)", 2), _bank("short", "खंड ख: व्याकरण", 20, 1, chapters=HINDI_GRAMMAR_CHAPTERS),
                 _s("writing", "खंड ग: लेखन", 3, 6), _bank("short", "खंड घ: पाठ्यपुस्तक (गद्य और पद्य)", 26, 1, chapters=HINDI_LESSON_CHAPTERS)],
    },
    "sanskrit": {
        "cyclic": [_s("passage", "खण्ड क: अपठित गद्यांश", 1), _bank("short", "खण्ड ख: व्याकरण", 10, 1, SANSKRIT_GRAMMAR),
                   _bank("short", "खण्ड ग: लघु-उत्तर", 5, 1, SANSKRIT_READING), _bank("long", "खण्ड घ: दीर्घ-उत्तर", 2, 3)],
        "term": [_s("passage", "खण्ड क: अपठित गद्यांश", 2), _bank("short", "खण्ड ख: व्याकरण", 22, 1, SANSKRIT_GRAMMAR),
                 _bank("short", "खण्ड ग: लघु-उत्तर", 15, 1, SANSKRIT_READING), _bank("long", "खण्ड घ: दीर्घ-उत्तर", 9, 3),
                 _s("writing", "खण्ड ङ: रचना", 1, 8)],
    },
}

# Language and Social Science papers have no multiple choice at all: every question is answered in writing.
# Maths and Science keep a few (3 in a 25-mark test, 10 in an 80-mark exam).
NO_CHOICE_SUBJECTS = ("english", "hindi", "sanskrit", "social-science")

INSTRUCTIONS = ["Answer all the questions.", "Write neatly. Marks are shown against each question.",
                "For multiple choice questions, write the letter of the correct option."]


def section_marks(subject: str, s: dict[str, Any]) -> float:
    """Marks a section is worth. A passage is worth what its questions add up to (see PASSAGE_MARKS)."""
    if s["kind"] == "passage":
        return s["count"] * PASSAGE_MARKS.get(subject, 5)
    return s["count"] * s["marks_each"]


def layouts_for(subject: str) -> list[dict[str, Any]]:
    out = []
    for kind, secs in SECTIONS.get(subject, {}).items():
        meta = KINDS[kind]
        out.append({"id": f"{subject}-{kind}", "subject": subject, "kind": kind, "name": meta["name"], "total_marks": meta["total"],
                    "duration": meta["duration"], "exam_name": meta["name"], "mix": MIX[kind], "instructions": INSTRUCTIONS,
                    "sections": secs, "marks": sum(section_marks(subject, s) for s in secs)})
    return out


def layout(layout_id: str) -> dict[str, Any] | None:
    subject, _, _ = layout_id.rpartition("-")
    return next((l for l in layouts_for(subject) if l["id"] == layout_id), None)


def from_saved(source_id: int, title: str, found: dict[str, Any]) -> dict[str, Any]:
    """A layout from a paper the parent kept in the content library. `found` is what was read from it (see paper_template):
    the total marks and the objective, short and long answer sections with their counts and marks each."""
    total = float(found.get("total_marks") or found.get("counted_marks") or 0)
    kind = "cyclic" if total <= 40 else "term"
    secs = [_s("bank", {"objective": "Objective questions", "short": "Short answer questions", "long": "Long answer questions"}[x["group"]],
               int(x["count"]), float(x["marks_each"]), x["group"]) for x in found.get("sections", [])]
    return {"id": f"src-{source_id}", "subject": "", "kind": kind, "name": f"{title} (your paper)", "total_marks": total,
            "duration": "", "exam_name": title, "mix": MIX[kind], "instructions": INSTRUCTIONS, "sections": secs,
            "marks": round(sum(s["count"] * s["marks_each"] for s in secs), 1), "from_paper": True}


def similarity(sections: list[dict[str, Any]], expected: list[tuple[str, float]]) -> int:
    """How alike a made paper is to a layout, 0 to 100: the share of marks each kind of section has (objective, short, long,
    passage, writing...), compared with the layout's. 100 means the same split of marks."""
    def shares(items: list[tuple[str, float]]) -> dict[str, float]:
        total = sum(m for _, m in items) or 1.0
        out: dict[str, float] = {}
        for key, m in items:
            out[key] = out.get(key, 0.0) + m / total
        return out
    got = shares([(s["kind"] if s["kind"] in ("passage", "writing", "map", "diagram") else s["group"], s["marks"]) for s in sections])
    want = shares(expected)
    keys = set(got) | set(want)
    return round(100 * (1 - 0.5 * sum(abs(got.get(k, 0.0) - want.get(k, 0.0)) for k in keys)))


def expected_marks(subject: str, lay: dict[str, Any]) -> list[tuple[str, float]]:
    """(kind, marks) for each section of a layout, as similarity() wants them."""
    return [(s["kind"] if s["kind"] in ("passage", "writing", "map", "diagram") else s["group"], section_marks(subject, s))
            for s in lay["sections"]]

