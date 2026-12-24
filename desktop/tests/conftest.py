import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from owlmate_local.app import create_app
from owlmate_local.config import REPO_DIR, Settings

SCHEMA = REPO_DIR / "data" / "schemas" / "question.schema.json"


def q(seq, type_="mcq", answer="A", sub_topic="Topic One", **extra):
    options = (
        [{"key": "A", "text": "True"}, {"key": "B", "text": "False"}]
        if type_ == "true_false"
        else [{"key": k, "text": f"Option {k}"} for k in "ABCD"]
    )
    code = {"mcq": "mcq", "true_false": "tf", "short": "short"}[type_]
    item = {
        "id": f"g6-ss-ch01-{code}-{seq:03d}",
        "grade": 6,
        "subject": "social-science",
        "chapter_no": 1,
        "chapter_title": "Test Chapter",
        "sub_topic": sub_topic,
        "type": type_,
        "difficulty": "easy",
        "bloom_level": "remember",
        "stem": f"Test question number {seq}?",
        "correct_answer": answer,
        "explanation": f"Because answer {answer} is right.",
        "marks": 1,
    }
    if type_ != "short":
        item["options"] = options
    item.update(extra)
    return item


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    d = tmp_path / "data"
    (d / "grade6" / "social-science").mkdir(parents=True)
    (d / "schemas").mkdir()
    shutil.copy(SCHEMA, d / "schemas" / "question.schema.json")
    questions = [
        q(1, answer="A", sub_topic="Topic One"),
        q(2, answer="C", sub_topic="Topic One"),
        q(3, answer="B", sub_topic="Topic Two"),
        q(1, type_="true_false", answer="B", sub_topic="Topic Two"),
        q(1, type_="short", answer="A model answer for the short question."),
    ]
    (d / "grade6" / "social-science" / "ch01.json").write_text(
        json.dumps({"meta": {"total_questions": len(questions)}, "questions": questions})
    )
    return d


@pytest.fixture
def settings(tmp_path: Path, data_dir: Path) -> Settings:
    return Settings(
        data_dir=data_dir,
        schema_path=data_dir / "schemas" / "question.schema.json",
        db_path=tmp_path / "var" / "owlmate.db",
        backup_dir=tmp_path / "var" / "backups",
        web_dir=REPO_DIR / "desktop" / "web",
    )


@pytest.fixture
def client(settings: Settings) -> TestClient:
    return TestClient(create_app(settings))
