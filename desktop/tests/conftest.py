import json
import re
import shutil
import sqlite3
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


@pytest.fixture
def app(settings: Settings, mailer: FakeMailer):
    return create_app(settings, mailer=mailer)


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
