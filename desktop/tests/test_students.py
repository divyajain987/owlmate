import json
import sqlite3

from fastapi.testclient import TestClient

from owlmate_local import db
from owlmate_local.app import create_app

from .conftest import STUDENT, register

CH = "g6-social-science-ch01"


def test_practice_needs_a_student(anon):
    for method, path in [
        ("get", "/api/me"), ("get", "/api/chapters"), ("get", "/api/progress"),
        ("post", "/api/rounds"), ("get", "/api/rounds/1"), ("get", "/api/backups"),
    ]:
        assert getattr(anon, method)(path).status_code == 401, path
    assert anon.get("/api/students").json() == []


def test_register_returns_profile_without_pin(anon):
    me = register(anon, first_name="  Aarav  ", parent_email="Parent@Example.com")
    assert me["first_name"] == "Aarav" and me["board_name"] == "CBSE" and me["grade"] == 6
    assert me["parent_email"] == "parent@example.com" and me["section"] == "B"
    assert "pin" not in json.dumps(me)
    assert anon.get("/api/me").json()["id"] == me["id"]  # signed in straight away
    assert anon.get("/api/students").json() == [
        {"id": me["id"], "first_name": "Aarav", "last_name": "Test", "grade": 6, "section": "B"}
    ]


def test_optional_fields_can_be_left_out(anon):
    me = register(anon, section="", date_of_birth="", parent_email="")
    assert (me["section"], me["date_of_birth"], me["parent_email"]) == (None, None, None)


def test_registration_errors_are_per_field(anon):
    r = anon.post("/api/students", json={
        **STUDENT, "first_name": " ", "school": "", "grade": "13", "board": "XYZ",
        "date_of_birth": "2999-01-01", "parent_email": "nope", "section": "<b>",
        "pin": "12a4",
    })
    assert r.status_code == 422
    fields = r.json()["detail"]["fields"]
    assert set(fields) == {
        "first_name", "school", "grade", "board", "date_of_birth", "parent_email", "section", "pin",
    }
    r = anon.post("/api/students", json={**STUDENT, "pin_confirm": "4321"})
    assert set(r.json()["detail"]["fields"]) == {"pin_confirm"}
    assert anon.get("/api/students").json() == []


def test_pin_stored_hashed(client, settings):
    conn = sqlite3.connect(settings.db_path)
    [stored] = conn.execute("SELECT pin_hash FROM students").fetchone()
    conn.close()
    assert stored.startswith("pbkdf2_sha256$") and "1234" not in stored


def test_sign_in_sign_out_and_wrong_pin(app, client):
    sid = client.get("/api/me").json()["id"]
    assert client.delete("/api/session").status_code == 204
    assert client.get("/api/me").status_code == 401
    other = TestClient(app)
    assert other.post("/api/session", json={"student_id": sid, "pin": "0000"}).status_code == 401
    assert other.get("/api/me").status_code == 401
    assert other.post("/api/session", json={"student_id": sid, "pin": "1234"}).status_code == 200
    assert other.get("/api/me").json()["id"] == sid
    assert other.post("/api/session", json={"student_id": 999, "pin": "1234"}).status_code == 401


def test_too_many_wrong_pins_locks_for_a_while(app, client):
    sid = client.get("/api/me").json()["id"]
    other = TestClient(app)
    for _ in range(5):
        assert other.post("/api/session", json={"student_id": sid, "pin": "0000"}).status_code == 401
    r = other.post("/api/session", json={"student_id": sid, "pin": "1234"})
    assert r.status_code == 429 and "Try again" in r.json()["detail"]


def test_students_only_see_their_own_rounds(app, client):
    r = client.post("/api/rounds", json={"chapter_key": CH}).json()
    q = r["questions"][0]["id"]
    client.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": q, "chosen": "A"})
    client.post(f"/api/rounds/{r['round_id']}/finish")

    sibling = TestClient(app)
    register(sibling, first_name="Riya", pin="9999", pin_confirm="9999")
    assert sibling.get(f"/api/rounds/{r['round_id']}").status_code == 404
    assert sibling.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": q, "chosen": "B"}).status_code == 404
    assert sibling.post("/api/rounds", json={"kind": "retry_wrong", "from_round_id": r["round_id"]}).status_code == 404
    p = sibling.get("/api/progress").json()
    assert p["answers"] == 0 and p["chapters"][0]["rounds"] == 0
    assert client.get("/api/progress").json()["answers"] == 1


def test_chapters_follow_the_students_grade(anon):
    register(anon, grade="7")
    assert anon.get("/api/chapters").json() == []
    assert anon.get("/api/progress").json()["chapters"] == []


def test_rounds_from_before_students_go_to_the_first_student(settings):
    # A database from before registration existed: v1 schema with one round.
    settings.db_path.parent.mkdir(parents=True)
    conn = sqlite3.connect(settings.db_path)
    conn.executescript(db.MIGRATIONS[0])
    conn.execute("PRAGMA user_version = 1")
    conn.execute(
        "INSERT INTO rounds (chapter_key, kind, question_ids, started_at, finished_at)"
        " VALUES (?, 'chapter', ?, '2026-12-24T10:00:00+00:00', '2026-12-24T10:05:00+00:00')",
        (CH, json.dumps(["g6-ss-ch01-mcq-001"])),
    )
    conn.commit()
    conn.close()

    app = create_app(settings)  # migrates to v2
    first = TestClient(app)
    register(first)
    assert first.get("/api/progress").json()["chapters"][0]["rounds"] == 1
    second = TestClient(app)
    register(second, first_name="Riya")
    assert second.get("/api/progress").json()["chapters"][0]["rounds"] == 0
