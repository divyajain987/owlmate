"""Read an old paper to learn its shape: the total marks and how the questions are split (how many objective, short
and long answer questions, and the marks each is worth). Used to fill in a new practice test.

Two ways, because old papers are often scans:
- a paper with real text (a text file, or a PDF made on a computer) is read by plain rules, on this computer;
- a scan or a photo needs Claude to look at the pages (the parent has to say yes to sending them).
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from .qbank import LONG_ANSWER_MARKS

NUM = r"(\d+(?:\.\d+)?)"
TOTAL = re.compile(r"(?:maximum|max\.?|total|full)\s*marks?\s*[:\-–=]?\s*" + NUM + r"|\bM\.?\s?M\.?\s*[:\-–=]\s*" + NUM, re.I)
START = re.compile(r"^\s*(?:Q\.?\s*)?(\d{1,2})\s*[\.\)]\s+\S")
SECTION = re.compile(r"^\s*(?:section|part)\s+[A-Za-z0-9IVX]+\b", re.I)
MARKS_IN = [re.compile(r"\[\s*" + NUM + r"\s*(?:marks?)?\s*\]", re.I), re.compile(r"\(\s*" + NUM + r"\s*marks?\s*\)", re.I),
            re.compile(r"\b" + NUM + r"\s*marks?\b", re.I)]
EACH = re.compile(r"\b" + NUM + r"\s*marks?\s*each\b", re.I)
OPTION = re.compile(r"^\s*\(?([A-Da-d])[\.\)]\s+\S")
OPTION_PAREN = re.compile(r"^\s*\(([A-Da-d])\)\s")
INLINE_OPTION = re.compile(r"(?:^|\s)\(?([A-Da-d])\)\s")
TRUE_FALSE = re.compile(r"true\s*(?:or|/)\s*false|सही\s*(?:या|/)\s*गलत", re.I)


def group_of(qtype: str, marks: float | None, has_options: bool = False) -> str:
    """objective, short or long, by the same rule the question bank uses (3 marks or more is a long answer)."""
    if qtype in ("mcq", "true_false") or has_options:
        return "objective"
    if qtype == "long" or (marks or 0) >= LONG_ANSWER_MARKS:
        return "long"
    return "short"


def _round_half(x: float) -> float:
    return round(x * 2) / 2


def summarise(items: list[tuple[str, float | None]], header_total: float | None, source: str, notes: list[str] | None = None) -> dict[str, Any]:
    """From (group, marks) per question to the sections a new test needs."""
    by: dict[str, list[float | None]] = {"objective": [], "short": [], "long": []}
    for g, m in items:
        by[g].append(m)
    defaults = {"objective": 1.0, "short": 2.0, "long": 5.0}
    sections = []
    for g in ("objective", "short", "long"):
        marks = [m for m in by[g] if m]
        if not by[g]:
            continue
        each = Counter(marks).most_common(1)[0][0] if marks else defaults[g]
        sections.append({"group": g, "count": len(by[g]), "marks_each": _round_half(each),
                         "marks": round(sum(marks) if marks else each * len(by[g]), 1)})
    counted = round(sum(s["marks"] for s in sections), 1)
    notes = list(notes or [])
    if header_total and abs(header_total - counted) > 0.01:
        notes.append(f"The paper says {header_total:g} marks but its questions add up to {counted:g}. Check the counts below.")
    return {"source": source, "total_marks": header_total or counted, "counted_marks": counted,
            "questions": len(items), "sections": sections, "notes": notes}


def analyse_text(text: str) -> dict[str, Any] | None:
    """Find the questions, their marks and kinds in a paper's text. None when it doesn't look like a paper."""
    lines = [ln.rstrip() for ln in text.replace("\r", "").split("\n")]
    header_total = None
    for ln in lines[:60]:
        m = TOTAL.search(ln)
        if m:
            header_total = float(m.group(1) or m.group(2))
            break
    blocks: list[tuple[list[str], float | None]] = []  # (lines of a question, default marks of its section)
    each_default: float | None = None
    for ln in lines:
        if SECTION.match(ln):
            e = EACH.search(ln)
            each_default = float(e.group(1)) if e else None
            blocks.append(([], None))  # a section heading ends the question before it
            continue
        if START.match(ln):
            blocks.append(([ln], each_default))
        elif blocks:
            blocks[-1][0].append(ln)
    items: list[tuple[str, float | None]] = []
    for block, default in blocks:
        if not block:
            continue
        body = "\n".join(block)
        marks = None
        for pat in MARKS_IN:
            ms = pat.findall(body)
            if ms:
                marks = float(ms[-1] if pat is MARKS_IN[0] else ms[0])
                break
        if marks is None:
            marks = default
        options = sum(1 for ln in block[1:] if OPTION.match(ln) or OPTION_PAREN.match(ln))
        inline = len(INLINE_OPTION.findall(body))  # options written along one line: (A) 5 (B) 6 (C) 7 (D) 8
        if options >= 2 or inline >= 3:
            g = "objective"
        elif TRUE_FALSE.search(body):
            g = "objective"
        else:
            g = group_of("short", marks)
        items.append((g, marks))
    if len(items) < 3:
        return None
    with_marks = sum(1 for _, m in items if m)
    notes = []
    if with_marks < len(items):
        notes.append(f"{len(items) - with_marks} question{'s' if len(items) - with_marks != 1 else ''} had no marks written, so the usual marks for that kind were assumed.")
    if header_total is None:
        notes.append("No total marks were written in the paper, so the total is the sum of the questions.")
    return summarise(items, header_total, "text", notes)


def from_ai(profile: dict[str, Any], found: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The same summary from what Claude read (the questions it recorded and the paper's own total)."""
    items = [(group_of(c["qtype"], c.get("marks")), c.get("marks")) for c in found]
    if not items:
        return None
    return summarise(items, profile.get("total_marks"), "ai", ["Read by Claude from the pages. Check the counts against your paper."])
