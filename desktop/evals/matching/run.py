"""Measure how well pasted syllabus text is matched to chapters, on the real question bank.

Queries are made from the bank itself, so no answers are invented:
- a chapter's title, with its subject known (the match must include that chapter),
- the same title with NO subject given (it must still find the chapter, and no chapter of another subject may come with it),
- a syllabus of three titles from one subject with no subject given (every matched chapter must be of that subject),
- a sub-topic name (the chapter it belongs to must be found, or be among those offered as ambiguous).
Run (from desktop/):  python evals/matching/run.py
"""

from __future__ import annotations

import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from owlmate_local.config import Settings
from owlmate_local.qbank import load_bank
from owlmate_local.topics import match_across

s = Settings.from_env()
bank = load_bank(s.data_dir, s.schema_path, s.kb_dir)
subjects: dict[str, list[dict]] = defaultdict(list)
for ch in bank.chapters.values():
    if ch.grade == 6:
        subjects[ch.subject].append({"key": ch.key, "chapter_no": ch.chapter_no, "title": ch.title,
                                     "sub_topics": sorted({q["sub_topic"] for q in ch.questions})})
owner = {c["key"]: subj for subj, chs in subjects.items() for c in chs}
rng = random.Random(7)


def found(r: dict, key: str) -> bool:
    return key in {m["key"] for m in r["matched"]} or any(key in {c["key"] for c in a["candidates"]} for a in r["ambiguous"])


counts = defaultdict(lambda: [0, 0])
misses: list[str] = []


def check(name: str, ok: bool, detail: str) -> None:
    counts[name][0] += ok
    counts[name][1] += 1
    if not ok:
        misses.append(f"{name}: {detail}")


for subj, chs in subjects.items():
    for c in chs:
        r = match_across(c["title"], subjects, subj)
        check("title, subject known", found(r, c["key"]), f"{subj} ch{c['chapter_no']} {c['title']!r}")
        r = match_across(c["title"], subjects, None)
        keys = [m["key"] for m in r["matched"]]
        wrong = any(owner[k] != subj for k in keys)
        asked = not keys and subj in {u["subject"] if isinstance(u, dict) else u for u in r["subject_unclear"]}
        check("title, subject unknown: not wrong", not wrong, f"{subj} ch{c['chapter_no']} {c['title']!r} -> {[(owner[k], k[-4:]) for k in keys]}")
        check("title, subject unknown: found, or asked which subject", c["key"] in keys or asked,
              f"{subj} ch{c['chapter_no']} {c['title']!r} -> {[(owner[k], k[-4:]) for k in keys]} unclear={r['subject_unclear']}")
        for t in c["sub_topics"][:2]:
            r = match_across(t, subjects, subj)
            check("sub-topic, subject known", found(r, c["key"]), f"{subj} ch{c['chapter_no']} {t!r}")
    for c in chs:
        deva = subj in ("hindi", "sanskrit")
        noisy = f"पाठ {c['chapter_no']}: {c['title']} (पूरा पाठ)" if deva else f"Revision of {c['title'].lower()} (complete chapter)"
        r = match_across(noisy, subjects, subj)
        check("title with extra words, subject known", found(r, c["key"]), f"{subj} {noisy!r} -> {[m['key'][-4:] for m in r['matched']]}")
        r = match_across(noisy, subjects, None)
        keys = [m["key"] for m in r["matched"]]
        check("title with extra words, subject unknown: not wrong", not any(owner[k] != subj for k in keys), f"{subj} {noisy!r} -> {[(owner[k], k[-4:]) for k in keys]}")
        words = c["title"].split()
        if len(words) >= 4 and not deva:
            cut = " ".join(words[:-1])
            r = match_across(cut, subjects, subj)
            check("title missing its last word, subject known", found(r, c["key"]), f"{subj} {cut!r}")
    for _ in range(6):
        pick = rng.sample(chs, min(3, len(chs)))
        r = match_across(", ".join(c["title"] for c in pick), subjects, None)
        want = {c["key"] for c in pick}
        got = {m["key"] for m in r["matched"]}
        check("3 titles, subject unknown: right subject only", bool(got) and all(owner[k] == subj for k in got),
              f"{subj} {[c['title'] for c in pick]} -> {[(owner[k], k[-4:]) for k in got]} unclear={r['subject_unclear']}")
        check("3 titles, subject unknown: all three found", want <= got, f"{subj} missing {[k[-4:] for k in want - got]}")

for name, (ok, n) in counts.items():
    print(f"{name}: {ok}/{n} ({100 * ok // max(n, 1)}%)")
for m in misses[:30]:
    print("  miss:", m)
