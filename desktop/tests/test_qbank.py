import json

from owlmate_local.config import REPO_DIR
from owlmate_local.qbank import load_bank

from .conftest import SCHEMA, q


def test_real_question_bank_is_valid():
    """Every file in data/ passes the schema and the grading rules."""
    bank = load_bank(REPO_DIR / "data", SCHEMA)
    assert bank.problems == []
    assert bank.chapters, "expected at least one chapter in data/"


def test_loads_chapter_and_counts_practice_questions(data_dir):
    bank = load_bank(data_dir, SCHEMA)
    assert bank.problems == []
    ch = bank.chapter("g6-social-science-ch01")
    assert ch.title == "Test Chapter"
    assert ch.summary()["practice_count"] == 4
    assert ch.summary()["later_count"] == 1


def test_bad_questions_are_skipped_and_reported(data_dir):
    path = data_dir / "grade6" / "social-science" / "ch02.json"
    bad_key = q(9, answer="E", chapter_no=2, id="g6-ss-ch02-mcq-009")
    no_stem = q(10, chapter_no=2, id="g6-ss-ch02-mcq-010")
    del no_stem["stem"]
    dup = q(1)  # same id as a question in ch01
    path.write_text(json.dumps({"questions": [bad_key, no_stem, dup]}))
    bank = load_bank(data_dir, SCHEMA)
    assert "g6-social-science-ch02" not in bank.chapters
    joined = "\n".join(bank.problems)
    assert "not one of the option keys" in joined
    assert "'stem' is a required property" in joined
    assert "duplicate id" in joined


def test_broken_json_is_reported(data_dir):
    (data_dir / "grade6" / "social-science" / "ch03.json").write_text("{ not json")
    bank = load_bank(data_dir, SCHEMA)
    assert any("ch03.json: can't read" in p for p in bank.problems)
