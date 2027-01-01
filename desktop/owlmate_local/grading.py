"""Deterministic grading. No AI here: answers are compared with the answer key."""

from __future__ import annotations

from typing import Any

from .qbank import OBJECTIVE_TYPES


class NotGradable(ValueError):
    """The question type needs AI grading (Phase 3), or the answer isn't one of the options."""


def grade(question: dict[str, Any], chosen: str) -> bool:
    if question["type"] not in OBJECTIVE_TYPES:
        raise NotGradable("Written answers are marked by the student after seeing the model answer")
    keys = {o["key"] for o in question.get("options", [])}
    choice = chosen.strip().upper()
    if choice not in keys:
        raise NotGradable(f"{chosen!r} is not one of the options {sorted(keys)}")
    return choice == question["correct_answer"].strip().upper()


# ---- written answers, marked against the answer key -----------------------------------------------------------------
#
# This is the default for short, fill-in-the-blank and long answers: the app compares what the student wrote with the model
# answer and gives marks (in halves). It is a plain comparison of the words that matter, with no AI, so it is exact for short
# answers (one word, a name, a number, a short phrase) and rough for long ones. The student can say a mark is wrong with the
# "Incorrect" button, which goes to the owner. When a question has nothing usable to compare with, nothing is marked here
# and the student marks it themself (see `grade_written` returning None).

import re
import unicodedata
from difflib import SequenceMatcher

STOP = {
    # English
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "of", "to", "in", "and", "it", "that", "this", "for", "on", "by",
    "with", "as", "at", "or", "so", "has", "have", "had", "his", "her", "their", "its", "from", "they", "he", "she", "i", "you",
    # Hindi
    "है", "हैं", "था", "थे", "थी", "हो", "का", "की", "के", "में", "से", "को", "और", "ने", "पर", "यह", "वह", "एक", "भी", "तो", "कि", "जो",
    "लिए", "द्वारा", "होता", "होती", "होते", "करना", "किया", "गया", "गई", "गए",
    # Sanskrit
    "च", "अस्ति", "सः", "सा", "तत्", "इति", "अपि", "एव",
    # units: a number is right with or without its unit
    "cm", "mm", "m", "km", "kg", "g", "mg", "l", "ml", "s", "sec", "min", "hr", "degree", "degrees", "rs", "rupee", "rupees",
    "metre", "metres", "meter", "meters", "litre", "litres", "units", "unit", "सेमी", "मीटर", "किलो", "रुपये", "रुपया",
}
PUNCT = re.compile(r"[\s\.,;:!?\"'“”‘’()\[\]{}\-–—_/\\।॥|•*]+")
SPLIT_ALTERNATIVES = re.compile(r"\s*(?:/|;|\bor\b|\bOR\b|\sया\s)\s*")
LABEL = re.compile(r"^\s*(?:model answer|answer|marking guide|उत्तर)\s*[:：]\s*", re.I)
ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\ufeff"), None)


def _keep(token: str) -> str:
    """Only letters, digits and the marks that belong to letters (Devanagari vowel signs): 72° becomes 72, 6.5 stays 6.5."""
    return "".join(ch for ch in token if unicodedata.category(ch)[0] in "LNM" or (ch == "." and token.count(".") == 1 and token[0].isdigit()))


def norm_tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFC", text or "").translate(ZERO_WIDTH).lower()
    # keep a decimal point inside a number (6.5) before the punctuation split would remove it
    text = re.sub(r"(?<=\d)\.(?=\d)", "\u2024", text)
    tokens = [t.replace("\u2024", ".") for t in PUNCT.split(text) if t]
    return [k for k in (_keep(t) for t in tokens) if k]


def content_tokens(text: str) -> list[str]:
    return [t for t in norm_tokens(text) if t not in STOP]


def all_tokens(text: str) -> list[str]:
    """When every word of an answer is a small one ("in", "the metre"): the words, but not the articles."""
    toks = norm_tokens(text)
    return [t for t in toks if t not in ("the", "a", "an")] or toks


def _round_half(x: float) -> float:
    return round(x * 2) / 2


def _alternatives(model: str) -> list[str]:
    """The answers that would be accepted: the model answer, each of its "/" or "या" alternatives, and what is in brackets."""
    model = LABEL.sub("", model.strip())
    out = [model]
    for part in SPLIT_ALTERNATIVES.split(model):
        if part and part != model:
            out.append(part)
    if "=" in model:  # a worked answer ("12 x 6 = 72"): the result after the last "=" is accepted on its own
        out.append(model.rsplit("=", 1)[1])
    inside = re.findall(r"[(（]([^)）]{2,80})[)）]", model)
    out += inside
    outside = re.sub(r"[(（][^)）]*[)）]", " ", model).strip()
    if outside and outside != model:
        out.append(outside)
    seen, uniq = set(), []
    for a in out:
        k = " ".join(norm_tokens(a))
        if k and k not in seen:
            seen.add(k)
            uniq.append(a)
    return uniq


def _token_hit(token: str, student: set[str]) -> bool:
    if token in student:
        return True
    if len(token) >= 4:  # spelling slips and endings (rivers/river, पढ़ा/पढ़ी)
        return any(SequenceMatcher(None, token, s).ratio() >= 0.84 for s in student if abs(len(s) - len(token)) <= 3)
    return False


def grade_written(question: dict[str, Any], answer_text: str) -> dict[str, Any] | None:
    """Marks for a written answer by comparing it with the answer key, or None when the key has nothing to compare with."""
    max_marks = float(question["marks"])
    model = (question.get("correct_answer") or "").strip()
    key_tokens = content_tokens(model) or all_tokens(model)  # an answer that is only a small word ("in", "on") is still an answer
    if not model:
        return None
    if not key_tokens:  # only signs, like ">": the answer must be the same signs
        same = " ".join((answer_text or "").split()).lower() == " ".join(model.split()).lower()
        return {"awarded": max_marks if same else 0.0, "max": max_marks, "matched": [], "missed": [] if same else [model], "method": "answer_key", "confidence": "high"}
    student_all = norm_tokens(answer_text)
    student = set(student_all)
    if not student_all:
        return {"awarded": 0.0, "max": max_marks, "matched": [], "missed": key_tokens[:6], "method": "answer_key", "confidence": "high"}
    # 1. short answers: the student's answer matches one accepted answer
    best, best_tokens = -1.0, []
    for alt in _alternatives(model):
        toks = list(dict.fromkeys(content_tokens(alt) or all_tokens(alt)))
        if not toks:
            continue
        hit = [t for t in toks if _token_hit(t, student)]
        cov = len(hit) / len(toks)
        if cov > best or (cov == best and len(toks) < len(best_tokens or toks)):
            best, best_tokens = cov, toks
    best = max(best, 0.0)
    short = len(best_tokens) <= 6
    if best >= 0.999:
        awarded = max_marks
    elif short:
        # a short answer is right or nearly right: marks follow how much of it was there
        awarded = _round_half(max_marks * best) if best >= 0.5 else 0.0
    else:
        # a longer answer: full marks when about 70% of the key words are there, in proportion below that
        awarded = _round_half(max_marks * min(1.0, best / 0.7))
    awarded = max(0.0, min(max_marks, awarded))
    if short and len(student) > 40 and best < 0.999:  # a long ramble that only brushes the answer
        awarded = min(awarded, max_marks / 2)
    matched = [t for t in best_tokens if _token_hit(t, student)]
    return {"awarded": float(awarded), "max": max_marks, "matched": matched, "missed": [t for t in best_tokens if t not in matched][:6],
            "method": "answer_key", "confidence": "high" if short else "rough"}
