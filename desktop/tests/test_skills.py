"""The skill map (skills.json) and the way questions link to it."""

import copy
import json
import shutil

import pytest

from owlmate_local.config import REPO_DIR
from owlmate_local.qbank import load_bank

from .conftest import SCHEMA, q

SKILLS_SCHEMA = SCHEMA.parent / "skills.schema.json"


def skill(n: int, ch: int = 1, **extra):
    item = {
        "id": f"g6-ss-ch{ch:02d}-s{n:02d}",
        "name": f"Skill number {n}",
        "section": "1.1",
        "summary": "What the skill is, in a sentence.",
        "difficulty_guide": {"easy": "easy things", "medium": "medium things", "hard": "hard things"},
        "question_types": ["mcq"],
        "prerequisites": [],
        "misconceptions": [{"id": "mixes-up-a-and-b", "text": "Thinks A and B are the same."}],
        "target": 10,
    }
    item.update(extra)
    return item


def skills_doc(skills, **extra):
    doc = {
        "grade": 6, "subject": "social-science", "textbook": "A textbook", "status": "draft",
        "difficulty_mix": {"easy": 0.4, "medium": 0.4, "hard": 0.2},
        "chapters": [{"chapter_no": 1, "title": "Chapter One", "skills": skills}],
    }
    doc.update(extra)
    return doc


@pytest.fixture
def bank_dir(data_dir):
    shutil.copy(SKILLS_SCHEMA, data_dir / "schemas" / "skills.schema.json")
    return data_dir


def write_skills(d, doc):
    (d / "grade6" / "social-science" / "skills.json").write_text(json.dumps(doc), encoding="utf-8")


def write_questions(d, questions):
    (d / "grade6" / "social-science" / "ch01.json").write_text(
        json.dumps({"meta": {"total_questions": len(questions)}, "questions": questions}), encoding="utf-8"
    )


def load(d):
    return load_bank(d, d / "schemas" / "question.schema.json")


def test_real_maths_skill_map_is_valid_and_covers_the_book():
    bank = load_bank(REPO_DIR / "data", SCHEMA)
    assert bank.problems == []
    maths = [s for s in bank.skills.values() if s["subject"] == "maths"]
    assert len(maths) >= 60
    assert {s["chapter_no"] for s in maths} == set(range(1, 11))
    for s in maths:
        assert s["misconceptions"], f"{s['id']} lists no misconceptions"
        assert set(s["difficulty_guide"]) == {"easy", "medium", "hard"}


def test_coverage_counts_only_live_questions_by_difficulty(bank_dir):
    write_skills(bank_dir, skills_doc([skill(1, target=10)]))
    qs = [
        q(1, answer="A", skill_id="g6-ss-ch01-s01", difficulty="easy"),
        q(2, answer="A", skill_id="g6-ss-ch01-s01", difficulty="hard"),
        q(3, answer="A", skill_id="g6-ss-ch01-s01", difficulty="easy", source="pending_review"),
    ]
    write_questions(bank_dir, qs)
    bank = load(bank_dir)
    assert bank.problems == []
    (row,) = bank.skill_coverage("social-science")
    assert row["have"] == {"easy": 1, "medium": 0, "hard": 1}
    assert row["want"] == {"easy": 4, "medium": 4, "hard": 2}


def test_question_with_unknown_skill_is_skipped_and_reported(bank_dir):
    write_skills(bank_dir, skills_doc([skill(1)]))
    write_questions(bank_dir, [q(1, answer="A", skill_id="g6-ss-ch01-s09"), q(2, answer="A")])
    bank = load(bank_dir)
    assert any("not in any skills.json" in p for p in bank.problems)
    assert "g6-ss-ch01-mcq-001" not in bank.questions
    assert "g6-ss-ch01-mcq-002" in bank.questions


def test_skill_from_another_chapter_is_refused(bank_dir):
    doc = skills_doc([skill(1)])
    doc["chapters"].append({"chapter_no": 2, "title": "Two", "skills": [skill(1, ch=2)]})
    write_skills(bank_dir, doc)
    write_questions(bank_dir, [q(1, answer="A", skill_id="g6-ss-ch02-s01")])
    assert any("different chapter" in p for p in load(bank_dir).problems)


def test_misconception_tag_rules(bank_dir):
    write_skills(bank_dir, skills_doc([skill(1)]))
    base = q(1, answer="A", skill_id="g6-ss-ch01-s01")

    def with_tag(key, tag):
        item = copy.deepcopy(base)
        for o in item["options"]:
            if o["key"] == key:
                o["misconception"] = tag
        return item

    write_questions(bank_dir, [with_tag("B", "mixes-up-a-and-b")])
    assert load(bank_dir).problems == []
    write_questions(bank_dir, [with_tag("B", "some-other-idea")])
    assert any("does not list" in p for p in load(bank_dir).problems)
    write_questions(bank_dir, [with_tag("A", "mixes-up-a-and-b")])
    assert any("is the correct answer" in p for p in load(bank_dir).problems)
    untied = q(1, answer="A")
    untied["options"][1]["misconception"] = "mixes-up-a-and-b"
    write_questions(bank_dir, [untied])
    assert any("no skill_id" in p for p in load(bank_dir).problems)


@pytest.mark.parametrize(
    "mutate, expected",
    [
        (lambda d: d["chapters"][0]["skills"].append(skill(1)), "duplicate skill id"),
        (lambda d: d["chapters"][0]["skills"][0].update(prerequisites=["g6-ss-ch01-s05"]), "unknown skill"),
        (lambda d: d["chapters"][0]["skills"][0].update(prerequisites=["g6-ss-ch01-s01"]), "needs itself"),
        (lambda d: d.update(difficulty_mix={"easy": 0.5, "medium": 0.5, "hard": 0.5}), "not 1"),
        (lambda d: d["chapters"][0]["skills"][0].update(id="g6-ss-ch02-s01"), "does not belong"),
        (lambda d: d["chapters"][0]["skills"][0].update(
            misconceptions=[{"id": "same-idea", "text": "First wrong idea."}, {"id": "same-idea", "text": "Second wrong idea."}]),
         "twice"),
        (lambda d: d["chapters"][0]["skills"][0].pop("summary"), "required"),
    ],
)
def test_bad_skill_maps_are_rejected_without_hiding_questions(bank_dir, mutate, expected):
    doc = skills_doc([skill(1)])
    mutate(doc)
    write_skills(bank_dir, doc)
    bank = load(bank_dir)
    assert any(expected in p for p in bank.problems), bank.problems
    assert bank.skills == {}
    assert bank.questions  # the questions without a skill are still loaded


def test_prerequisite_loop_is_rejected(bank_dir):
    doc = skills_doc([skill(1, prerequisites=["g6-ss-ch01-s02"]), skill(2, prerequisites=["g6-ss-ch01-s01"])])
    write_skills(bank_dir, doc)
    assert any("loop" in p for p in load(bank_dir).problems)


def test_everything_still_loads_without_a_skill_map(data_dir):
    bank = load_bank(data_dir, data_dir / "schemas" / "question.schema.json")
    assert bank.problems == [] and bank.skills == {}
