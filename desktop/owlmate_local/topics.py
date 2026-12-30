"""Find which chapters a pasted topic list is about, without AI.

A student pastes or uploads the topics for a test ("Fractions, symmetry, chapter 7 to 9, prime
numbers"). Each part of the list is compared with the chapter titles and sub-topic names of one
subject by the words they share. Anything unsure is shown back to the student, never guessed:
a part that fits several chapters equally is listed as "ambiguous" and a part that fits nothing is
listed as "not found", and the student picks. Nothing here changes any data.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

MAX_TEXT_CHARS = 20_000
MAX_SEGMENTS = 200
AMBIGUOUS_ABOVE = 3  # a part that fits more chapters than this is too general to choose for them

# Words that say nothing about the topic.
_STOP = frozenset(
    """a an the of and or in on at to for with from by is are was were be as it its this that these those
    chapter chapters ch lesson lessons unit units topic topics test exam exams paper syllabus portion
    cover covers covering include includes including all some also etc about into your my our
    का की के को से में पर और या एवं तथा है हैं था थी थे यह वह ये वे एक भी तो ही कि जो क्या कौन कैसे
    पाठ पाठः अध्याय इकाई पाठ्यक्रम सहित आदि
    च अपि तथा अस्ति सन्ति अहम् त्वम् सः सा तत् इदम् किम् पाठः अध्यायः""".split()
)
# A word is letters, digits and the marks that belong to them. Devanagari vowel signs and the virama are marks, not letters,
# so a plain \w split would cut every Hindi and Sanskrit word into single consonants.
_WORD = re.compile(r"(?:[^\W_]|[\u0300-\u036f\u0900-\u0903\u093a-\u094f\u0951-\u0957\u0962\u0963])+", re.UNICODE)
_DEVA_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_DEVA = re.compile(r"[\u0900-\u097f]")
_LATIN = re.compile(r"[A-Za-z]")


def norm(text: str) -> str:
    """One spelling for the same thing: composed Unicode, no nukta dots, Devanagari digits as 0-9, lower case."""
    text = unicodedata.normalize("NFC", text).translate(_DEVA_DIGITS).replace("\u093c", "")
    text = unicodedata.normalize("NFC", text.replace("ँ", "ं"))  # chandrabindu and anusvara are written either way
    return text.lower()


def script_of(text: str) -> str:
    """"devanagari" when most letters are Devanagari (Hindi or Sanskrit), "latin" when most are Latin, else "mixed"."""
    d, l = len(_DEVA.findall(text)), len(_LATIN.findall(text))
    if d and d >= 2 * l:
        return "devanagari"
    if l and l >= 2 * d:
        return "latin"
    return "mixed"
_NUMBERING = re.compile(r"^\s*(?:[-*•·>]+|\(?\d{1,2}[.)]|\(?[a-z][.)])\s+", re.IGNORECASE)
_CHAPTER_REF = re.compile(
    r"(?:\b(?:chapters?|ch|lessons?|units?)|पाठ|अध्याय|इकाई)\.?\s*((?:\d{1,2}(?:\s*(?:,|&|and|-|–|—|to|through|से|और|तथा)\s*)?)+)", re.IGNORECASE
)


def stem(word: str) -> str:
    """Strip the commonest English endings so 'fractions' and 'fraction' compare equal."""
    if not word.isascii() or len(word) <= 3:
        return word
    for end, repl in (("ies", "y"), ("ing", ""), ("es", ""), ("ed", ""), ("s", "")):
        if word.endswith(end) and len(word) - len(end) + len(repl) >= 3:
            word = word[: len(word) - len(end)] + repl
            break
    return word


def terms(text: str) -> frozenset[str]:
    out = set()
    for w in _WORD.findall(norm(text)):
        if w in _STOP or w.isdigit():
            continue
        out.add(stem(w))
    return frozenset(out)


def chapter_numbers(text: str) -> set[int]:
    """Chapter numbers named outright: "chapter 7", "ch 3-5", "lessons 1, 2 and 4", "पाठ 3 से 5"."""
    found: set[int] = set()
    for m in _CHAPTER_REF.finditer(norm(text)):
        for n in re.finditer(r"(\d{1,2})(?:\s*(?:-|–|—|to|through|से)\s*(\d{1,2}))?", m.group(1)):
            first = int(n.group(1))
            last = int(n.group(2)) if n.group(2) else None
            if last is not None and 0 < last - first < 30:
                found.update(range(first, last + 1))
            else:
                found.add(first)
                if last is not None:
                    found.add(last)
    return found


def segments(text: str) -> list[str]:
    parts = re.split(r"[\n\r;,|•·]+|\s+[-–—]\s+", text)
    out = []
    for p in parts:
        p = _NUMBERING.sub("", p).strip(" \t.:-–—")
        if len(p) >= 2:
            out.append(p)
    return out[:MAX_SEGMENTS]


def _score(seg: frozenset[str], chapter_terms: frozenset[str], sub_topics: list[frozenset[str]]) -> tuple[float, str]:
    """How well one part of the list names a chapter, and which of its words it matched."""
    best, why = 0.0, ""
    if chapter_terms:
        shared = seg & chapter_terms
        if shared:
            s = len(shared) / len(chapter_terms)
            if len(shared) == len(seg):
                s = max(s, 0.6)  # the whole part sits inside the title: "magnets" for "Exploring Magnets"
            else:
                s *= min(1.0, 1.5 * len(shared) / len(seg))  # a part mostly about other things counts less
            if s >= 0.5 and s > best:
                best, why = s, "chapter title"
    for sub in sub_topics:
        shared = seg & sub
        if not shared or not sub:
            continue
        s = len(shared) / len(sub)
        # a part naming only a small piece of a long sub-topic is not enough; a part that is much
        # longer than the sub-topic is probably about something else too
        if len(shared) >= 2 or len(sub) == 1:
            s = s * min(1.0, 1.5 * len(shared) / len(seg))
            if s > best:
                best, why = s, "sub-topic"
    return best, why


def match_topics(text: str, chapters: list[dict[str, Any]], use_numbers: bool = True) -> dict[str, Any]:
    """`chapters` are one subject's chapters: {key, chapter_no, title, sub_topics: [str]}. Chapter numbers ("chapters 1
    to 3") are only meaningful for one known subject, so `use_numbers` is off when the subject isn't known."""
    text = text[:MAX_TEXT_CHARS]
    info = [
        {**c, "t": terms(c["title"]), "subs": [terms(s) for s in c["sub_topics"]]}
        for c in chapters
    ]
    matched: dict[str, dict[str, Any]] = {}
    ambiguous: list[dict[str, Any]] = []
    not_found: list[str] = []

    def add(c: dict[str, Any], because: str, score: float = 1.0, via: str = "number") -> None:
        entry = matched.setdefault(c["key"], {"key": c["key"], "chapter_no": c["chapter_no"], "title": c["title"], "because": [], "score": 0.0, "via": via})
        if because not in entry["because"]:
            entry["because"].append(because)
        if score > entry["score"]:
            entry["score"], entry["via"] = score, via

    for n in sorted(chapter_numbers(text) if use_numbers else ()):
        hit = [c for c in info if c["chapter_no"] == n]
        if hit:
            add(hit[0], f"chapter {n}")

    def rank(g: frozenset[str]) -> list[tuple[float, str, dict[str, Any]]]:
        scored = ((s, why, c) for c in info for s, why in [_score(g, c["t"], c["subs"])])
        return sorted((x for x in scored if x[0] >= 0.5), key=lambda x: (-x[0], x[2]["chapter_no"]))

    def take(label: str, scored: list[tuple[float, str, dict[str, Any]]]) -> None:
        top = scored[0][0]
        close = [x for x in scored if x[0] >= top - 0.15]
        if len(close) > AMBIGUOUS_ABOVE:
            ambiguous.append({"text": label, "candidates": [
                {"key": c["key"], "chapter_no": c["chapter_no"], "title": c["title"]} for _, _, c in close]})
            return
        for sc, why, c in close:
            add(c, f"“{label}” ({why})", score=sc, via="title" if why == "chapter title" else "sub-topic")

    for seg in segments(text):
        g = terms(seg)
        if not g:
            # "Chapter 7" or "2 and 4" (left over from "chapters 1, 2 and 4") were handled above
            if not chapter_numbers(seg) and not re.fullmatch(r"[\d\s,&to–—-]*(?:and[\d\s,&to–—-]*)*", seg.lower()):
                not_found.append(seg)
            continue
        whole = rank(g)
        if whole and whole[0][0] >= 0.9:  # the whole part names a chapter or sub-topic outright
            take(seg, whole)
            continue
        # "Magnets and measurement of length" may be two topics: look at each side of an "and" too
        pieces = [p.strip() for p in re.split(r"\s+(?:and|&)\s+", seg, flags=re.IGNORECASE) if p.strip()]
        found_any = False
        if len(pieces) > 1:
            for piece in pieces:
                pg = terms(piece)
                part = rank(pg) if pg else []
                if part:
                    take(piece, part)
                    found_any = True
        if whole and not found_any:
            take(seg, whole)
        elif not whole and not found_any:
            not_found.append(seg)

    return {
        "matched": sorted(matched.values(), key=lambda m: m["chapter_no"]),
        "ambiguous": ambiguous,
        "not_found": not_found[:30],
    }


# Hindi and Sanskrit share a script, so words can't tell them apart: the subject must be told, or guessed carefully.
DEVANAGARI_SUBJECTS = ("hindi", "sanskrit")


def match_across(text: str, subjects: dict[str, list[dict[str, Any]]], subject: str | None = None) -> dict[str, Any]:
    """Match a syllabus to chapters when the subject may not be known.

    With a subject, only that subject's chapters are looked at (and chapter numbers count). Without one, each subject is
    tried by its words alone, subjects of the wrong script are ruled out, and only the clearly best subject is used: a
    Hindi syllabus must not bring in Sanskrit chapters. If two subjects fit equally well (Hindi and Sanskrit), nothing is
    chosen and `subject_unclear` names them so the person can pick. A syllabus that names only chapter numbers needs a subject.
    """
    if subject is not None:
        r = match_topics(text, subjects.get(subject, []))
        return {**r, "subject": subject, "subject_guess": None, "subject_unclear": [], "needs_subject": False}
    script = script_of(text)
    results: dict[str, dict[str, Any]] = {}
    for subj, chapters in subjects.items():
        if not chapters:
            continue
        if script == "devanagari" and subj not in DEVANAGARI_SUBJECTS:
            continue
        r = match_topics(text, chapters, use_numbers=False)
        if r["matched"] or r["ambiguous"]:
            results[subj] = r
    if not results:
        needs = bool(chapter_numbers(text))
        return {"matched": [], "ambiguous": [], "not_found": [seg for seg in segments(text) if not chapter_numbers(seg)][:30], "subject": None,
                "subject_guess": None, "subject_unclear": [], "needs_subject": needs}
    # a subject is as strong as its best matches: a whole chapter title counts more than a shared sub-topic word
    weight = {}
    for subj, r in results.items():
        strengths = [m["score"] * (1.25 if m["via"] == "title" else 1.0) for m in r["matched"]]
        # the best single match decides; several weak matches must not beat one clear one
        weight[subj] = (max(strengths) if strengths else 0.0) + 0.03 * max(len(strengths) - 1, 0) + 0.02 * len(r["ambiguous"])
    best = max(weight.values())
    leaders = [s for s, w in weight.items() if w >= best - 1e-9]
    if len(leaders) > 1:
        return {"matched": [], "ambiguous": [], "not_found": [], "subject": None, "subject_guess": None,
                "subject_unclear": sorted(leaders), "needs_subject": False}
    top = leaders[0]
    return {**results[top], "subject": top, "subject_guess": top, "subject_unclear": [], "needs_subject": False}
