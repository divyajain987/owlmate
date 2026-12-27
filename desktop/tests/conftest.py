import json
import re
import shutil
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from owlmate_local.app import create_app
from owlmate_local.ai import AiError
from owlmate_local.config import REPO_DIR, AiSettings, Settings

SCHEMA = REPO_DIR / "data" / "schemas" / "question.schema.json"


def q(seq, type_="mcq", answer="A", sub_topic="Topic One", **extra):
    options = (
        [{"key": "A", "text": "True"}, {"key": "B", "text": "False"}]
        if type_ == "true_false"
        else [{"key": k, "text": f"Option {k}"} for k in "ABCD"]
    )
    code = {"mcq": "mcq", "true_false": "tf", "short": "short", "diagram": "diagram"}[type_]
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
    if type_ in ("mcq", "true_false"):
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
        # a type students cannot practise yet (written answers are covered by tests/test_written.py)
        q(1, type_="diagram", answer="A model answer for the diagram question."),
    ]
    # A chapter made only of drafted questions: hidden from students until a parent approves them.
    drafts = [
        q(n, answer=a, id=f"g6-ss-ch05-mcq-{n:03d}", chapter_no=5, chapter_title="Draft Chapter",
          sub_topic="Drafted topic", source="pending_review")
        for n, a in [(1, "A"), (2, "B"), (3, "C")]
    ]
    (d / "grade6" / "social-science" / "ch05.json").write_text(
        json.dumps({"meta": {"total_questions": len(drafts)}, "questions": drafts})
    )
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
        ui_dir=tmp_path / "no-ui",  # never the real build, so tests don't depend on having run npm
        library_dir=tmp_path / "library",  # never the real library of uploaded books
        kb_dir=tmp_path / "knowledge",  # never the real folder of approved questions from papers
        ai=AiSettings(api_key="not-a-real-key"),  # never reaches Anthropic: tests pass in a FakeAi
        secret_path=tmp_path / "var" / "secret.key",  # never the real key that signs reminder links
        public_url="http://owlmate.test",
    )


PARENT = {
    "first_name": "Priya",
    "last_name": "Test",
    "email": "priya@example.com",
    "password": "correct horse",
    "password_confirm": "correct horse",
}
PASSWORD = PARENT["password"]

CHILD = {
    "first_name": "Aarav",
    "last_name": "Test",
    "username": "aarav",
    "password": "secret1",
    "password_confirm": "secret1",
    "school": "Test Public School",
    "board": "CBSE",
    "grade": "6",
    "section": "B",
    "date_of_birth": "2014-05-01",
}
CHILD_PASSWORD = CHILD["password"]


class FakeMailer:
    """Stands in for SMTP: keeps what would have been sent."""

    configured = True

    def __init__(self) -> None:
        self.sent: list[tuple[str, str, str]] = []
        self.fail = False

    def send(self, to: str, subject: str, body: str) -> None:
        from owlmate_local.mailer import MailError

        if self.fail:
            raise MailError("Couldn't send the email (OSError). Check the mail settings in config.env.")
        self.sent.append((to, subject, body))

    def last_code(self, to: str) -> str:
        for sent_to, _, body in reversed(self.sent):
            if sent_to == to:
                return re.search(r"\b(\d{6})\b", body).group(1)
        raise AssertionError(f"no email was sent to {to}")


def register(client: TestClient, **overrides):
    """Register a parent only (no code yet). Returns the response."""
    return client.post("/api/parents", json={**PARENT, **overrides})


def sign_up(client: TestClient, mailer: FakeMailer, **overrides) -> dict:
    """Register a parent, then confirm the email with the emailed code. Returns the session info
    ({"role": "parent", "profile": ...}); the client is now logged in as that parent."""
    data = {**PARENT, **overrides}
    r = client.post("/api/parents", json=data)
    assert r.status_code == 201, r.text
    email = data["email"].strip().lower()
    r = client.post("/api/verify", json={"email": email, "code": mailer.last_code(email)})
    assert r.status_code == 200, r.text
    return r.json()


def add_child(parent_client: TestClient, **overrides) -> dict:
    r = parent_client.post("/api/parent/children", json={**CHILD, **overrides})
    assert r.status_code == 201, r.text
    return r.json()


def backdate_codes(settings: Settings, seconds: int = 120) -> None:
    """Make every emailed code look `seconds` older (for the resend wait)."""
    conn = sqlite3.connect(settings.db_path)
    conn.execute(
        "UPDATE email_codes SET created_at = strftime('%Y-%m-%dT%H:%M:%S+00:00',"
        " datetime(created_at, ?))", (f"-{seconds} seconds",)
    )
    conn.commit()
    conn.close()


ADMIN_EMAIL = "owner@example.com"
ADMIN_PASSWORD = "owner password 1"


def make_admin(settings: Settings, email: str = ADMIN_EMAIL, password: str = ADMIN_PASSWORD, name: str = "Owner") -> None:
    """Owner accounts only exist because someone made one at the terminal; tests do the same directly."""
    from owlmate_local.students import hash_password

    conn = sqlite3.connect(settings.db_path)
    conn.execute(
        "INSERT INTO admins (email, name, password_hash, created_at) VALUES (?, ?, ?, '2026-12-24T10:00:00+00:00')",
        (email, name, hash_password(password)),
    )
    conn.commit()
    conn.close()


@pytest.fixture
def mailer() -> FakeMailer:
    return FakeMailer()


class FakeAi:
    """Stands in for Claude: records what it was sent and answers with `result` (or fails with `error`)."""

    model = "fake-model"

    def __init__(self) -> None:
        self.configured = True
        self.calls: list[dict] = []
        self.error: str | None = None
        self.result: dict | None = None

    def call(self, *, system, content, tool, max_tokens=16000):
        self.calls.append({"system": system, "content": content, "tool": tool})
        if self.error:
            raise AiError(self.error)
        return (self.result if self.result is not None else paper_result()), {"input_tokens": 1200, "output_tokens": 300}


def paper_result() -> dict:
    """A small paper as Claude might read it: two ready questions, one without an answer, one that needs a
    picture, and one whose chapter couldn't be told."""
    return {
        "profile": {"title": "Half-yearly test", "language": "en", "total_marks": 20, "has_answer_key": True,
                    "sections": [{"name": "A", "question_type": "mcq", "count": 2, "marks_each": 1}],
                    "marking_notes": "One mark each; no negative marking."},
        "questions": [
            {"number": "1", "page": 1, "type": "mcq", "stem": "Which river is called the Ganga of the South?", "difficulty": "easy",
             "options": [{"key": "a", "text": "Godavari"}, {"key": "B", "text": "Yamuna"}, {"key": "C", "text": "Indus"}, {"key": "D", "text": "Sutlej"}],
             "answer": "A", "answer_from_paper": True, "explanation": "The Godavari is the longest river of peninsular India.",
             "marks": 1, "bloom_level": "remember", "chapter_no": 1, "sub_topic": "Rivers", "confidence": 0.95},
            {"number": "2", "page": 1, "type": "true_false", "stem": "True or false: the Himalayas are a young fold mountain range.",
             "difficulty": "medium", "difficulty_reason": "Needs a little geography reasoning.", "answer": "True", "answer_from_paper": False,
             "explanation": "", "marks": 1, "chapter_no": 1, "sub_topic": "Mountains", "confidence": 0.9},
            {"number": "3", "page": 2, "type": "short", "stem": "Explain why the monsoon matters to Indian farmers.", "difficulty": "hard",
             "answer": "", "answer_from_paper": False, "marks": 3, "chapter_no": 1, "confidence": 0.7,
             "marking_points": [{"point": "Rain waters the crops", "marks": 1.5}, {"point": "Farming depends on it", "marks": 1.5}]},
            {"number": "4", "page": 2, "type": "mcq", "stem": "Look at the map and name the marked state.", "difficulty": "easy", "needs_figure": True,
             "options": [{"key": "A", "text": "Kerala"}, {"key": "B", "text": "Goa"}], "answer": "B", "answer_from_paper": False,
             "marks": 1, "chapter_no": 1, "confidence": 0.5},
            {"number": "5", "page": 2, "type": "mcq", "stem": "Name the capital of an imaginary country in this paper.", "difficulty": "easy",
             "options": [{"key": "A", "text": "Alpha"}, {"key": "B", "text": "Beta"}], "answer": "A", "answer_from_paper": True,
             "marks": 1, "chapter_no": 99, "confidence": 0.8},
        ],
    }


@pytest.fixture
def ai() -> FakeAi:
    return FakeAi()


@pytest.fixture
def app(settings: Settings, mailer: FakeMailer, ai: FakeAi):
    return create_app(settings, mailer=mailer, ai=ai)


@pytest.fixture
def anon(app) -> TestClient:
    """Nobody logged in."""
    return TestClient(app)


@pytest.fixture
def parent(app, mailer) -> TestClient:
    """A registered, confirmed, logged-in parent with no children yet."""
    c = TestClient(app)
    sign_up(c, mailer)
    return c


@pytest.fixture
def client(app, parent) -> TestClient:
    """A logged-in Grade 6 child (username aarav), added by `parent`. Separate browser from `parent`."""
    add_child(parent)
    c = TestClient(app)
    r = c.post("/api/session/child", json={"username": "aarav", "password": CHILD_PASSWORD})
    assert r.status_code == 200, r.text
    return c


@pytest.fixture
def admin(app, settings) -> TestClient:
    """The app owner, logged in."""
    make_admin(settings)
    c = TestClient(app)
    r = c.post("/api/session/admin", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, r.text
    return c
