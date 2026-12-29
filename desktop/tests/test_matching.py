"""Finding chapters from a pasted syllabus: Devanagari words, Hindi versus Sanskrit, and unknown subjects."""

import json
import shutil

import pytest

from owlmate_local import topics
from owlmate_local.topics import match_across, match_topics, script_of, terms

from .conftest import SCHEMA


def chapter(key, no, title, subs=()):
    return {"key": key, "chapter_no": no, "title": title, "sub_topics": list(subs)}


HINDI = [chapter("g6-hindi-ch01", 1, "मातृभूमि", ["कवि परिचय"]), chapter("g6-hindi-ch02", 2, "चेतक की वीरता"),
         chapter("g6-hindi-ch03", 3, "हार की जीत"), chapter("g6-hindi-ch04", 4, "व्याकरण: संज्ञा")]
SANSKRIT = [chapter("g6-sanskrit-ch01", 1, "शब्दपरिचयः प्रथमः"), chapter("g6-sanskrit-ch02", 2, "विद्यालयः"),
            chapter("g6-sanskrit-ch03", 3, "वृक्षाः"), chapter("g6-sanskrit-ch04", 4, "व्याकरण: संज्ञा")]
MATHS = [chapter("g6-maths-ch01", 1, "Patterns in Mathematics"), chapter("g6-maths-ch02", 2, "Perimeter and Area")]
SOCIAL = [chapter("g6-social-science-ch01", 1, "Locating Places on the Earth"), chapter("g6-social-science-ch02", 2, "Local Government in Rural Areas")]
ALL = {"hindi": HINDI, "sanskrit": SANSKRIT, "maths": MATHS, "social-science": SOCIAL}


def test_devanagari_words_are_not_cut_into_single_letters():
    assert terms("मातृभूमि, चेतक की वीरता") == {"मातृभूमि", "चेतक", "वीरता"}  # "की" is a stop word; the others stay whole
    assert terms("पाठ ३ से ५") == set()  # chapter words and digits (Devanagari digits too) are not topics


def test_the_script_of_a_syllabus_is_told_apart():
    assert script_of("चेतक की वीरता") == "devanagari" and script_of("Fractions and decimals") == "latin"
    assert script_of("Chapter 1 चेतक की वीरता और Fractions") == "mixed"


def test_chapter_numbers_in_hindi_and_with_devanagari_digits():
    assert topics.chapter_numbers("पाठ ३ से ५") == {3, 4, 5}
    assert topics.chapter_numbers("अध्याय 2 और 4") == {2, 4}
    assert topics.chapter_numbers("Chapters 1 to 3") == {1, 2, 3}


def test_a_hindi_title_matches_only_that_hindi_chapter():
    r = match_across("चेतक की वीरता", ALL, "hindi")
    assert [m["key"] for m in r["matched"]] == ["g6-hindi-ch02"] and r["subject"] == "hindi"


def test_a_hindi_syllabus_with_no_subject_given_never_brings_in_sanskrit():
    r = match_across("मातृभूमि, चेतक की वीरता, हार की जीत", ALL, None)
    assert {m["key"] for m in r["matched"]} == {"g6-hindi-ch01", "g6-hindi-ch02", "g6-hindi-ch03"}
    assert r["subject_guess"] == "hindi" and r["subject_unclear"] == []


def test_a_sanskrit_syllabus_with_no_subject_given_never_brings_in_hindi():
    r = match_across("विद्यालयः, वृक्षाः", ALL, None)
    assert {m["key"] for m in r["matched"]} == {"g6-sanskrit-ch02", "g6-sanskrit-ch03"} and r["subject_guess"] == "sanskrit"


def test_a_title_both_subjects_share_asks_which_subject_instead_of_guessing():
    r = match_across("व्याकरण: संज्ञा", ALL, None)
    assert r["matched"] == [] and r["subject_unclear"] == ["hindi", "sanskrit"]
    assert [m["key"] for m in match_across("व्याकरण: संज्ञा", ALL, "sanskrit")["matched"]] == ["g6-sanskrit-ch04"]


def test_chapter_numbers_without_a_subject_ask_for_one_but_work_with_one():
    r = match_across("Chapters 1 to 2", ALL, None)
    assert r["matched"] == [] and r["needs_subject"] is True  # "chapter 1" is a different chapter in every subject
    r = match_across("पाठ 1 से 2", ALL, "hindi")
    assert [m["key"] for m in r["matched"]] == ["g6-hindi-ch01", "g6-hindi-ch02"]  # only Hindi, never the Sanskrit chapters 1 and 2


def test_the_subject_with_the_clearest_match_wins_over_one_that_shares_a_word():
    r = match_across("Perimeter and Area", ALL, None)
    assert [m["key"] for m in r["matched"]] == ["g6-maths-ch02"]  # not the Social Science chapters about "Areas"


def test_latin_text_never_matches_hindi_or_sanskrit_chapters():
    r = match_across("Patterns in Mathematics", ALL, None)
    assert {m["key"] for m in r["matched"]} == {"g6-maths-ch01"}


def test_match_topics_does_not_expand_numbers_when_told_not_to():
    assert match_topics("chapters 1 to 2", MATHS, use_numbers=False)["matched"] == []
    assert len(match_topics("chapters 1 to 2", MATHS)["matched"]) == 2


# ---- through the parent's syllabus route -------------------------------------------------------------

@pytest.fixture
def data_dir(tmp_path):
    d = tmp_path / "data"
    (d / "schemas").mkdir(parents=True)
    shutil.copy(SCHEMA, d / "schemas" / "question.schema.json")
    for subj, code, chapters in (("hindi", "hin", HINDI), ("sanskrit", "san", SANSKRIT)):
        (d / "grade6" / subj).mkdir(parents=True)
        for c in chapters:
            qs = [{"id": f"g6-{code}-ch{c['chapter_no']:02d}-mcq-{n:03d}", "grade": 6, "subject": subj, "chapter_no": c["chapter_no"],
                   "chapter_title": c["title"], "sub_topic": c["sub_topics"][0] if c["sub_topics"] else "प्रश्न", "type": "mcq", "difficulty": "easy",
                   "bloom_level": "remember", "stem": f"{c['title']} का प्रश्न {n}?", "options": [{"key": k, "text": k} for k in "ABCD"],
                   "correct_answer": "A", "explanation": "क्योंकि विकल्प A सही है।", "marks": 1} for n in range(1, 4)]
            (d / "grade6" / subj / f"ch{c['chapter_no']:02d}.json").write_text(json.dumps({"meta": {"total_questions": len(qs)}, "questions": qs}, ensure_ascii=False))
    return d


def test_the_syllabus_route_keeps_hindi_and_sanskrit_apart(parent, client):
    url = "/api/parent/calendar/syllabus/match"
    hindi = parent.post(url, json={"text": "मातृभूमि, चेतक की वीरता"}).json()
    assert {m["key"] for m in hindi["matched"]} == {"g6-hindi-ch01", "g6-hindi-ch02"} and hindi["subject_guess"] == "hindi"
    assert all(m["subject"] == "hindi" and m["subject_name"] == "Hindi" for m in hindi["matched"])
    both = parent.post(url, json={"text": "व्याकरण: संज्ञा"}).json()
    assert both["matched"] == [] and [u["subject"] for u in both["subject_unclear"]] == ["hindi", "sanskrit"]
    numbers = parent.post(url, json={"text": "पाठ 1 से 3"}).json()
    assert numbers["matched"] == [] and numbers["needs_subject"] is True
    only = parent.post(url, json={"text": "पाठ 1 से 3", "subject": "hindi"}).json()
    assert [m["key"] for m in only["matched"]] == ["g6-hindi-ch01", "g6-hindi-ch02", "g6-hindi-ch03"]
