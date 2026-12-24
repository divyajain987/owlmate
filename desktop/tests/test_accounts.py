"""Parents, children, and the wall between them."""

import json
import sqlite3
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from owlmate_local import db
from owlmate_local.app import create_app
from owlmate_local.students import hash_password

from .conftest import (
    CHILD, CHILD_PASSWORD, PARENT, PASSWORD, FakeMailer, add_child, backdate_codes, register, sign_up,
)

CH = "g6-social-science-ch01"
EMAIL = PARENT["email"]


def parent_login(client, email=EMAIL, password=PASSWORD):
    return client.post("/api/session/parent", json={"email": email, "password": password})


def child_login(client, username="aarav", password=CHILD_PASSWORD):
    return client.post("/api/session/child", json={"username": username, "password": password})


# ---- parent registration, email codes, login ------------------------------------------------------

def test_nothing_works_without_logging_in(anon):
    for method, path in [
        ("get", "/api/me"), ("get", "/api/chapters"), ("get", "/api/progress"), ("post", "/api/rounds"),
        ("get", "/api/rounds/1"), ("get", "/api/parent/children"), ("post", "/api/parent/children"),
        ("get", "/api/parent/backups"),
    ]:
        assert getattr(anon, method)(path).status_code == 401, path


def test_registering_sends_a_code_and_does_not_log_in(anon, mailer):
    r = register(anon)
    assert r.status_code == 201 and r.json() == {"pending_verification": True, "email": EMAIL}
    assert anon.get("/api/me").status_code == 401
    [(to, subject, body)] = mailer.sent
    assert to == EMAIL and "verification code" in subject and "Priya" in body
    assert mailer.last_code(EMAIL) in body and PASSWORD not in body
    assert parent_login(anon).status_code == 403  # can't log in until the email is confirmed


def test_confirming_the_code_logs_in_as_a_parent(anon, mailer):
    register(anon, email="Priya@Example.com ")  # case and spaces don't matter
    r = anon.post("/api/verify", json={"email": EMAIL, "code": mailer.last_code(EMAIL)})
    assert r.status_code == 200
    info = r.json()
    assert info["role"] == "parent" and info["profile"]["email"] == EMAIL
    assert "password" not in json.dumps(info)
    assert anon.get("/api/me").json() == info
    assert anon.post("/api/verify", json={"email": EMAIL, "code": mailer.last_code(EMAIL)}).status_code == 400


def test_parent_registration_errors_are_per_field(anon, mailer):
    r = register(anon, first_name=" ", email="nope", password="short", password_confirm="short")
    assert r.status_code == 422
    assert set(r.json()["detail"]["fields"]) == {"first_name", "email", "password"}
    assert set(register(anon, password_confirm="different one").json()["detail"]["fields"]) == {"password_confirm"}
    assert set(register(anon, email="a@b.co", password="a@b.co", password_confirm="a@b.co").json()["detail"]["fields"]) == {"password"}
    assert mailer.sent == []


def test_password_and_code_are_stored_hashed(parent, anon, mailer, settings):
    register(anon, email="other@example.com")
    code = mailer.last_code("other@example.com")
    conn = sqlite3.connect(settings.db_path)
    stored = " ".join(str(v) for row in conn.execute(
        "SELECT password_hash FROM parents UNION ALL SELECT code_hash || salt FROM email_codes") for v in row)
    conn.close()
    assert "pbkdf2_sha256$" in stored and PASSWORD not in stored and code not in stored


def test_wrong_codes_are_counted_and_five_burns_the_code(anon, mailer, settings):
    register(anon)
    good = mailer.last_code(EMAIL)
    bad = "000000" if good != "000000" else "111111"
    for _ in range(5):
        assert anon.post("/api/verify", json={"email": EMAIL, "code": bad}).status_code == 400
    r = anon.post("/api/verify", json={"email": EMAIL, "code": good})
    assert r.status_code == 400 and "Too many" in r.json()["detail"]
    backdate_codes(settings)
    assert anon.post("/api/verify/resend", json={"email": EMAIL}).status_code == 200
    assert anon.post("/api/verify", json={"email": EMAIL, "code": mailer.last_code(EMAIL)}).status_code == 200


def test_expired_code_is_refused(anon, mailer, settings):
    register(anon)
    conn = sqlite3.connect(settings.db_path)
    conn.execute("UPDATE email_codes SET expires_at = '2020-01-01T00:00:00+00:00'")
    conn.commit()
    conn.close()
    r = anon.post("/api/verify", json={"email": EMAIL, "code": mailer.last_code(EMAIL)})
    assert r.status_code == 400 and "expired" in r.json()["detail"]


def test_resend_waits_a_minute_and_replaces_the_old_code(anon, mailer, settings):
    register(anon)
    first = mailer.last_code(EMAIL)
    r = anon.post("/api/verify/resend", json={"email": EMAIL})
    assert r.status_code == 429 and len(mailer.sent) == 1
    backdate_codes(settings)
    assert anon.post("/api/verify/resend", json={"email": EMAIL}).status_code == 200
    second = mailer.last_code(EMAIL)
    if second != first:
        assert anon.post("/api/verify", json={"email": EMAIL, "code": first}).status_code == 400
    assert anon.post("/api/verify", json={"email": EMAIL, "code": second}).status_code == 200
    assert anon.post("/api/verify/resend", json={"email": "nobody@example.com"}).json() == {"ok": True}


def test_registering_again_before_confirming_replaces_the_details(anon, mailer):
    register(anon, first_name="Typo", password="first password", password_confirm="first password")
    assert register(anon, first_name="Priya").status_code == 201 and len(mailer.sent) == 1
    info = anon.post("/api/verify", json={"email": EMAIL, "code": mailer.last_code(EMAIL)}).json()
    assert info["profile"]["first_name"] == "Priya"
    anon.delete("/api/session")
    assert parent_login(anon, password="first password").status_code == 401
    assert parent_login(anon).status_code == 200


def test_cannot_register_a_confirmed_email_again(parent, anon):
    r = register(anon, first_name="Someone else")
    assert r.status_code == 409 and "already registered" in r.json()["detail"]["fields"]["email"]


def test_parent_login_and_logout(app, parent):
    assert parent.delete("/api/session").status_code == 204
    assert parent.get("/api/me").status_code == 401
    other = TestClient(app)
    r = parent_login(other, email=" PRIYA@example.com ")
    assert r.status_code == 200 and r.json()["role"] == "parent"
    assert other.delete("/api/session").status_code == 204
    assert other.get("/api/me").status_code == 401


def test_wrong_password_and_unknown_email_look_the_same_and_lock_after_five(app, parent):
    other = TestClient(app)
    a, b = parent_login(other, password="wrong password"), parent_login(other, email="nobody@example.com")
    assert a.status_code == b.status_code == 401 and a.json() == b.json()
    for _ in range(4):
        parent_login(other, password="wrong password")
    r = parent_login(other)
    assert r.status_code == 429 and "Try again" in r.json()["detail"]


def test_logging_in_before_confirming_asks_to_confirm(anon, mailer, settings):
    register(anon)
    backdate_codes(settings)
    r = parent_login(anon)
    assert r.status_code == 403 and r.json()["detail"]["code"] == "unverified"
    assert len(mailer.sent) == 2
    assert anon.post("/api/verify", json={"email": EMAIL, "code": mailer.last_code(EMAIL)}).status_code == 200


def test_forgot_and_reset_parent_password(app, parent, mailer, settings):
    other = TestClient(app)
    assert parent_login(other).status_code == 200
    assert other.post("/api/password/forgot", json={"email": "nobody@example.com"}).json() == {"ok": True}
    assert len(mailer.sent) == 1
    backdate_codes(settings)
    assert other.post("/api/password/forgot", json={"email": EMAIL}).json() == {"ok": True}
    code = mailer.last_code(EMAIL)
    reset = {"email": EMAIL, "code": code, "password": "a brand new one", "password_confirm": "a brand new one"}
    assert other.post("/api/password/reset", json={**reset, "password": "short", "password_confirm": "short"}).status_code == 422
    bad = "000000" if code != "000000" else "111111"
    assert other.post("/api/password/reset", json={**reset, "code": bad}).status_code == 400
    assert other.post("/api/password/reset", json=reset).status_code == 200
    assert other.post("/api/password/reset", json=reset).status_code == 400
    assert parent.get("/api/me").status_code == 401  # everyone logged out
    assert parent_login(other).status_code == 401
    assert parent_login(other, password="a brand new one").status_code == 200


def test_email_must_be_set_up_and_failures_do_not_leak(settings, anon, mailer):
    off = FakeMailer()
    off.configured = False
    c = TestClient(create_app(settings, mailer=off))
    assert c.get("/api/health").json()["email_configured"] is False
    r = register(c)
    assert r.status_code == 503 and "Email isn't set up" in r.json()["detail"]
    mailer.fail = True
    r = register(anon)
    assert r.status_code == 502 and "config.env" in r.json()["detail"]


# ---- children ------------------------------------------------------------------------------------

def test_parent_adds_several_children(parent):
    a = add_child(parent)
    b = add_child(parent, first_name="Riya", username="riya.t", grade="8", section="")
    assert a["username"] == "aarav" and a["has_password"] and "password_hash" not in json.dumps(a)
    assert b["grade"] == 8 and b["section"] is None
    names = [c["first_name"] for c in parent.get("/api/parent/children").json()]
    assert names == ["Aarav", "Riya"]


def test_child_registration_errors_are_per_field(parent):
    r = parent.post("/api/parent/children", json={
        **CHILD, "first_name": " ", "school": "", "grade": "13", "board": "XYZ", "username": "A!",
        "date_of_birth": "2999-01-01", "section": "<b>", "password": "abc", "password_confirm": "abc",
    })
    assert r.status_code == 422
    assert set(r.json()["detail"]["fields"]) == {
        "first_name", "school", "grade", "board", "username", "date_of_birth", "section", "password"}
    r = parent.post("/api/parent/children", json={**CHILD, "password_confirm": "different"})
    assert set(r.json()["detail"]["fields"]) == {"password_confirm"}
    r = parent.post("/api/parent/children", json={**CHILD, "password": "aarav", "password_confirm": "aarav"})
    assert set(r.json()["detail"]["fields"]) == {"password"}
    assert parent.get("/api/parent/children").json() == []


def test_usernames_are_unique_across_all_families(app, parent, mailer):
    add_child(parent)
    other = TestClient(app)
    sign_up(other, mailer, email="second@example.com")
    r = other.post("/api/parent/children", json={**CHILD, "username": "AARAV", "first_name": "Another"})
    assert r.status_code == 409 and "taken" in r.json()["detail"]["fields"]["username"]
    assert other.get("/api/parent/children").json() == []


def test_child_login_and_logout(app, client):
    assert client.get("/api/me").json()["role"] == "child"
    assert client.delete("/api/session").status_code == 204
    assert client.get("/api/me").status_code == 401
    other = TestClient(app)
    r = child_login(other, username=" AARAV ")
    assert r.status_code == 200 and r.json()["profile"]["first_name"] == "Aarav"
    shown = json.dumps(r.json())
    assert "password_hash" not in shown and CHILD_PASSWORD not in shown and "parent_id" not in shown


def test_wrong_child_password_and_unknown_username_look_the_same_and_lock(app, client):
    other = TestClient(app)
    a, b = child_login(other, password="nope nope"), child_login(other, username="ghost")
    assert a.status_code == b.status_code == 401 and a.json() == b.json()
    for _ in range(4):
        child_login(other, password="nope nope")
    assert child_login(other).status_code == 429


# ---- the wall between parent and child -----------------------------------------------------------

PARENT_PAGES = [
    ("get", "/api/parent/children"), ("post", "/api/parent/children"),
    ("patch", "/api/parent/children/1"), ("post", "/api/parent/children/1/login"),
    ("get", "/api/parent/children/1/progress"), ("get", "/api/parent/children/1/rounds/1"),
    ("patch", "/api/parent/profile"),
    ("get", "/api/parent/backups"), ("post", "/api/parent/backups"), ("get", "/api/parent/backups/owlmate-x.db"),
]
CHILD_PAGES = [
    ("get", "/api/chapters"), ("post", "/api/rounds"), ("get", "/api/rounds/1"),
    ("post", "/api/rounds/1/finish"), ("get", "/api/progress"),
]


def test_a_childs_session_is_refused_by_every_parent_page(client):
    for method, path in PARENT_PAGES:
        r = getattr(client, method)(path, **({"json": {}} if method in {"post", "patch"} else {}))
        assert r.status_code == 403, (method, path, r.status_code)
        assert "parents" in r.json()["detail"]


def test_a_parents_session_is_refused_by_every_student_page(client, parent):
    for method, path in CHILD_PAGES:
        r = getattr(parent, method)(path, **({"json": {}} if method == "post" else {}))
        assert r.status_code == 403, (method, path, r.status_code)


def test_parent_and_child_logins_are_not_interchangeable(app, parent, client):
    other = TestClient(app)
    assert child_login(other, username=EMAIL, password=PASSWORD).status_code == 401
    assert child_login(other, username="priya", password=PASSWORD).status_code == 401
    assert parent_login(other, email="aarav", password=CHILD_PASSWORD).status_code == 401
    assert parent_login(other, email=EMAIL, password=CHILD_PASSWORD).status_code == 401


def test_a_parent_and_child_can_share_an_email_address(app, mailer):
    """Children have no email at all, so there is nothing to collide with the parent's."""
    shared = "family@example.com"
    p = TestClient(app)
    sign_up(p, mailer, email=shared)
    kid = add_child(p, username="family-kid")
    assert "email" not in kid
    c = TestClient(app)
    assert child_login(c, username="family-kid").status_code == 200
    assert child_login(TestClient(app), username=shared).status_code == 401  # an email isn't a child login
    assert c.get("/api/parent/children").status_code == 403


def test_a_parent_session_locks_after_20_idle_minutes_but_a_childs_does_not(parent, client, settings):
    assert parent.get("/api/parent/children").status_code == 200
    old = (datetime.now(timezone.utc) - timedelta(minutes=21)).isoformat(timespec="seconds")
    conn = sqlite3.connect(settings.db_path)
    conn.execute("UPDATE sessions SET last_seen = ?", (old,))
    conn.commit()
    conn.close()
    r = parent.get("/api/parent/children")
    assert r.status_code == 401 and "log in" in r.json()["detail"].lower()
    assert client.get("/api/chapters").status_code == 200


def test_activity_keeps_a_parent_session_alive(parent, settings):
    conn = sqlite3.connect(settings.db_path)
    recent = (datetime.now(timezone.utc) - timedelta(minutes=15)).isoformat(timespec="seconds")
    conn.execute("UPDATE sessions SET last_seen = ?", (recent,))
    conn.commit()
    assert parent.get("/api/parent/children").status_code == 200  # refreshes last_seen
    now = conn.execute("SELECT last_seen FROM sessions").fetchone()[0]
    conn.close()
    assert now > recent


# ---- what a parent can do ------------------------------------------------------------------------

def test_a_parent_only_sees_their_own_children(app, parent, client, mailer):
    kid_id = parent.get("/api/parent/children").json()[0]["id"]
    other = TestClient(app)
    sign_up(other, mailer, email="second@example.com")
    assert other.get("/api/parent/children").json() == []
    for method, path in [
        ("get", f"/api/parent/children/{kid_id}/progress"), ("get", f"/api/parent/children/{kid_id}/rounds/1"),
        ("patch", f"/api/parent/children/{kid_id}"), ("post", f"/api/parent/children/{kid_id}/login"),
    ]:
        r = getattr(other, method)(path, **({"json": {}} if method in {"post", "patch"} else {}))
        assert r.status_code in (404, 422), (method, path, r.status_code)
        assert r.status_code != 200


def test_parent_sees_the_childs_progress_and_rounds(parent, client):
    r = client.post("/api/rounds", json={"chapter_key": CH}).json()
    ids = [q["id"] for q in r["questions"]]
    for qid, choice in zip(ids, ["A", "A", "A", "B"]):
        client.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": qid, "chosen": choice})
    client.post(f"/api/rounds/{r['round_id']}/finish")

    [kid] = parent.get("/api/parent/children").json()
    assert kid["answers"] == 4 and kid["days_practised"] == 1
    assert kid["latest_round"]["percent"] == 50 and kid["latest_round"]["round_id"] == r["round_id"]
    p = parent.get(f"/api/parent/children/{kid['id']}/progress").json()
    assert p["child"]["first_name"] == "Aarav" and p["answers"] == 4
    assert p["chapters"] == client.get("/api/progress").json()["chapters"]
    rr = parent.get(f"/api/parent/children/{kid['id']}/rounds/{r['round_id']}").json()
    assert rr["correct"] == 2 and rr["total"] == 4
    assert parent.get(f"/api/parent/children/{kid['id']}/rounds/999").status_code == 404


def test_parent_edits_a_childs_details_and_the_grade_changes_what_they_see(parent, client):
    [kid] = parent.get("/api/parent/children").json()
    assert len(client.get("/api/chapters").json()) == 1
    body = {k: CHILD[k] for k in ("first_name", "last_name", "school", "board", "section", "date_of_birth")}
    r = parent.patch(f"/api/parent/children/{kid['id']}", json={**body, "grade": "7", "school": "New School"})
    assert r.status_code == 200 and r.json()["grade"] == 7 and r.json()["school"] == "New School"
    assert client.get("/api/chapters").json() == []
    assert parent.patch(f"/api/parent/children/{kid['id']}", json={**body, "grade": "0"}).status_code == 422


def test_parent_resets_a_childs_login_after_retyping_their_own_password(app, parent, client):
    [kid] = parent.get("/api/parent/children").json()
    url = f"/api/parent/children/{kid['id']}/login"
    new = {"username": "aarav", "password": "newpass1", "password_confirm": "newpass1"}
    wrong = parent.post(url, json={**new, "parent_password": "not my password"})
    assert wrong.status_code == 422 and "parent_password" in wrong.json()["detail"]["fields"]
    assert child_login(TestClient(app)).status_code == 200  # unchanged
    assert parent.post(url, json={**new, "password": "abc", "password_confirm": "abc", "parent_password": PASSWORD}).status_code == 422
    assert parent.post(url, json={**new, "username": "A!", "parent_password": PASSWORD}).status_code == 422

    assert parent.post(url, json={**new, "parent_password": PASSWORD}).status_code == 200
    assert client.get("/api/me").status_code == 401  # the child was logged out
    other = TestClient(app)
    assert child_login(other).status_code == 401
    assert child_login(other, password="newpass1").status_code == 200


def test_a_parent_can_change_a_childs_username_but_not_to_a_taken_one(parent, client):
    add_child(parent, first_name="Riya", username="riya")
    [aarav, riya] = parent.get("/api/parent/children").json()
    assert aarav["username"] == "aarav"
    url = f"/api/parent/children/{aarav['id']}/login"
    body = {"username": "riya", "password": "newpass1", "password_confirm": "newpass1", "parent_password": PASSWORD}
    assert parent.post(url, json=body).status_code == 409
    assert parent.post(url, json={**body, "username": "aarav2"}).json()["username"] == "aarav2"


def test_parent_edits_their_own_name(parent):
    r = parent.patch("/api/parent/profile", json={"first_name": " Priya ", "last_name": "Sharma"})
    assert r.status_code == 200 and r.json()["profile"]["last_name"] == "Sharma"
    assert parent.patch("/api/parent/profile", json={"first_name": "", "last_name": "x"}).status_code == 422


def test_children_only_see_their_own_rounds(app, parent, client):
    r = client.post("/api/rounds", json={"chapter_key": CH}).json()
    add_child(parent, first_name="Riya", username="riya")
    sibling = TestClient(app)
    child_login(sibling, username="riya")
    assert sibling.get(f"/api/rounds/{r['round_id']}").status_code == 404
    assert sibling.get("/api/progress").json()["answers"] == 0


# ---- upgrades ------------------------------------------------------------------------------------

def make_v3_database(settings, *, with_unconfirmed=False):
    """A database as left by the previous version: an email + password student, and a round."""
    settings.db_path.parent.mkdir(parents=True)
    conn = sqlite3.connect(settings.db_path)
    for sql in db.MIGRATIONS[:3]:
        conn.executescript(sql)
    conn.execute("PRAGMA user_version = 3")
    stamp = "2026-12-24T10:00:00+00:00"
    conn.execute(
        "INSERT INTO students (first_name, last_name, school, board, grade, section, date_of_birth,"
        " parent_email, email, email_verified_at, password_hash, created_at)"
        " VALUES ('Old', 'Student', 'Old School', 'CBSE', 6, 'B', NULL, NULL, 'family@example.com', ?, ?, ?)",
        (stamp, hash_password("old password"), stamp),
    )
    if with_unconfirmed:
        conn.execute(
            "INSERT INTO students (first_name, last_name, school, board, grade, email, password_hash,"
            " created_at) VALUES ('Never', 'Confirmed', 'S', 'CBSE', 6, 'typo@example.com', ?, ?)",
            (hash_password("whatever1"), stamp),
        )
    conn.execute(
        "INSERT INTO rounds (chapter_key, kind, question_ids, started_at, student_id)"
        " VALUES (?, 'chapter', ?, ?, 1)", (CH, json.dumps(["g6-ss-ch01-mcq-001"]), stamp))
    conn.execute("INSERT INTO sessions VALUES ('abc', 1, ?)", (stamp,))
    conn.commit()
    conn.close()


def test_upgrading_from_email_students_makes_a_parent_and_a_child(settings, mailer):
    make_v3_database(settings, with_unconfirmed=True)
    app = create_app(settings, mailer=mailer)

    backups = list(settings.db_path.parent.glob("owlmate.db.before-v4-*.bak"))
    assert len(backups) == 1
    old = sqlite3.connect(backups[0])
    assert old.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 2  # the copy keeps everything
    old.close()

    conn = sqlite3.connect(settings.db_path)
    assert conn.execute("SELECT email, first_name FROM parents").fetchall() == [("family@example.com", "Old")]
    assert conn.execute("SELECT parent_id, username, password_hash, first_name FROM students").fetchall() == [
        (1, None, None, "Old")]  # the unconfirmed sign-up is gone; the child has no login yet
    assert conn.execute("SELECT student_id FROM rounds").fetchone() == (1,)
    assert conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0
    conn.close()

    p = TestClient(app)
    assert parent_login(p, email="family@example.com", password="old password").status_code == 200
    [kid] = p.get("/api/parent/children").json()
    assert kid["has_password"] is False
    c = TestClient(app)
    assert child_login(c, username="old").status_code == 401  # can't log in until a parent sets one

    r = p.post(f"/api/parent/children/{kid['id']}/login", json={
        "username": "old.kid", "password": "kidpass1", "password_confirm": "kidpass1",
        "parent_password": "old password"})
    assert r.status_code == 200
    assert child_login(c, username="old.kid", password="kidpass1").status_code == 200
    assert c.get("/api/chapters").json()[0]["key"] == CH


def test_upgrading_through_every_version_from_the_pin_era(settings, mailer):
    settings.db_path.parent.mkdir(parents=True)
    conn = sqlite3.connect(settings.db_path)
    conn.executescript(db.MIGRATIONS[0])
    conn.executescript(db.MIGRATIONS[1])
    conn.execute("PRAGMA user_version = 2")
    conn.execute(
        "INSERT INTO students (first_name, last_name, school, board, grade, pin_hash, created_at)"
        " VALUES ('Old', 'Pin', 'School', 'CBSE', 6, 'x$1$00$00', '2026-12-24T10:00:00+00:00')")
    conn.execute(
        "INSERT INTO rounds (chapter_key, kind, question_ids, started_at, student_id)"
        " VALUES (?, 'chapter', ?, '2026-12-24T10:00:00+00:00', 1)", (CH, json.dumps(["g6-ss-ch01-mcq-001"])))
    conn.commit()
    conn.close()

    app = create_app(settings, mailer=mailer)
    conn = sqlite3.connect(settings.db_path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == len(db.MIGRATIONS)
    assert conn.execute("SELECT COUNT(*) FROM parents").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0
    assert conn.execute("SELECT student_id FROM rounds").fetchone() == (None,)
    conn.close()

    p = TestClient(app)
    sign_up(p, mailer)
    add_child(p)  # the first child to be added inherits rounds nobody owns
    conn = sqlite3.connect(settings.db_path)
    assert conn.execute("SELECT student_id FROM rounds").fetchone() == (1,)
    conn.close()


# ---- removing a child ----------------------------------------------------------------------------

def play_round(child_client, answers=("A", "A")):
    r = child_client.post("/api/rounds", json={"chapter_key": CH}).json()
    for q, choice in zip(r["questions"], answers):
        child_client.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": q["id"], "chosen": choice})
    child_client.post(f"/api/rounds/{r['round_id']}/finish")
    return r["round_id"]


def delete_body(**kw):
    return {"parent_password": PASSWORD, "confirm_name": "Aarav", **kw}


def test_removing_a_child_needs_the_parents_password_and_the_childs_name(parent, client):
    [kid] = parent.get("/api/parent/children").json()
    url = f"/api/parent/children/{kid['id']}/delete"
    r = parent.post(url, json=delete_body(parent_password="not my password"))
    assert r.status_code == 422 and "parent_password" in r.json()["detail"]["fields"]
    r = parent.post(url, json=delete_body(confirm_name="Someone"))
    assert r.status_code == 422 and "confirm_name" in r.json()["detail"]["fields"]
    assert len(parent.get("/api/parent/children").json()) == 1  # nothing happened


def test_removing_a_child_deletes_their_data_after_saving_a_backup(app, parent, client, settings):
    rid = play_round(client)
    add_child(parent, first_name="Riya", username="riya")
    riya = TestClient(app)
    child_login(riya, username="riya")
    riya_round = play_round(riya)
    [aarav, _riya] = parent.get("/api/parent/children").json()

    r = parent.post(f"/api/parent/children/{aarav['id']}/delete", json=delete_body(confirm_name=" aarav "))
    assert r.status_code == 200 and r.json()["backup"].startswith("owlmate-")

    # the backup was taken BEFORE the deletion, so it still has Aarav's round
    copy = sqlite3.connect(settings.backup_dir / r.json()["backup"])
    assert copy.execute("SELECT COUNT(*) FROM answers").fetchone()[0] == 4
    assert copy.execute("SELECT COUNT(*) FROM students WHERE username = 'aarav'").fetchone()[0] == 1
    copy.close()

    conn = sqlite3.connect(settings.db_path)
    assert conn.execute("SELECT COUNT(*) FROM students WHERE username = 'aarav'").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM rounds WHERE id = ?", (rid,)).fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM answers").fetchone()[0] == 2  # only Riya's remain
    conn.close()
    assert [c["first_name"] for c in parent.get("/api/parent/children").json()] == ["Riya"]
    assert client.get("/api/me").status_code == 401           # his open session ended
    assert child_login(TestClient(app)).status_code == 401     # and he can't log in any more
    assert riya.get(f"/api/rounds/{riya_round}").status_code == 200  # a sibling is untouched
    add_child(parent, username="aarav")  # the username is free again


def test_a_parent_cannot_remove_another_familys_child_and_a_child_cannot_remove_anyone(app, parent, client, mailer):
    [kid] = parent.get("/api/parent/children").json()
    other = TestClient(app)
    sign_up(other, mailer, email="second@example.com")  # a different family, with their own password
    url = f"/api/parent/children/{kid['id']}/delete"
    body = {"parent_password": PASSWORD, "confirm_name": "Aarav"}
    assert other.post(url, json=body).status_code == 404  # right password, but not their child
    assert client.post(url, json=body).status_code == 403  # a child's session can't remove anyone
    assert len(parent.get("/api/parent/children").json()) == 1


# ---- changing a parent's email -------------------------------------------------------------------

NEW = "priya.new@example.com"


def start_change(parent, email=NEW, password=PASSWORD):
    return parent.post("/api/parent/email/change", json={"email": email, "password": password})


def test_changing_email_sends_the_code_to_the_new_address_and_the_old_one_keeps_working(app, parent, mailer):
    before = len(mailer.sent)
    r = start_change(parent)
    assert r.status_code == 200 and r.json()["profile"]["pending_email"] == NEW
    assert r.json()["profile"]["email"] == EMAIL
    [(to, subject, body)] = mailer.sent[before:]
    assert to == NEW and "change your email" in subject and PASSWORD not in body
    other = TestClient(app)
    assert parent_login(other).status_code == 200                      # old email still works
    assert parent_login(TestClient(app), email=NEW).status_code == 401  # new one not yet


def test_typing_the_code_switches_the_email_logs_out_other_devices_and_notifies_the_old_address(app, parent, mailer):
    laptop = TestClient(app)
    assert parent_login(laptop).status_code == 200
    start_change(parent)
    code = mailer.last_code(NEW)
    bad = "000000" if code != "000000" else "111111"
    assert parent.post("/api/parent/email/confirm", json={"code": bad}).status_code == 400
    r = parent.post("/api/parent/email/confirm", json={"code": code})
    assert r.status_code == 200
    assert r.json()["profile"]["email"] == NEW and r.json()["profile"]["pending_email"] is None

    assert parent.get("/api/me").json()["profile"]["email"] == NEW      # this device stays logged in
    assert laptop.get("/api/me").status_code == 401                     # the other one doesn't
    assert parent_login(TestClient(app), email=NEW).status_code == 200
    assert parent_login(TestClient(app)).status_code == 401              # the old email is retired
    to, subject, body = mailer.sent[-1]
    assert to == EMAIL and "changed" in subject and NEW in body
    assert parent.post("/api/parent/email/confirm", json={"code": code}).status_code == 400  # used up


def test_email_change_safeguards(app, parent, mailer, settings):
    assert start_change(parent, password="not my password").status_code == 422
    assert start_change(parent, email="nope").status_code == 422
    assert start_change(parent, email=EMAIL.upper()).status_code == 422   # it's already theirs
    assert parent.post("/api/parent/email/confirm", json={"code": "123456"}).status_code == 400  # nothing pending

    other = TestClient(app)
    sign_up(other, mailer, email="taken@example.com")
    r = start_change(parent, email="taken@example.com")
    assert r.status_code == 409 and "already registered" in r.json()["detail"]["fields"]["email"]

    sent = len(mailer.sent)
    assert start_change(parent).status_code == 200
    assert start_change(parent).status_code == 429          # not again within a minute
    assert len(mailer.sent) == sent + 1
    backdate_codes(settings)
    assert start_change(parent).status_code == 200          # after a minute, a new code
    assert parent.post("/api/parent/email/confirm", json={"code": mailer.last_code(NEW)}).status_code == 200


def test_an_unconfirmed_signup_with_the_new_address_does_not_block_the_change(app, parent, mailer):
    stranger = TestClient(app)
    register(stranger, email=NEW)  # never confirmed
    assert start_change(parent).status_code == 200
    assert parent.post("/api/parent/email/confirm", json={"code": mailer.last_code(NEW)}).status_code == 200
    assert parent.get("/api/me").json()["profile"]["email"] == NEW


def test_email_change_needs_email_set_up_a_parent_session_and_the_codes_do_not_cross(settings, anon, client, parent, mailer):
    assert anon.post("/api/parent/email/change", json={"email": NEW, "password": "x"}).status_code == 401
    assert client.post("/api/parent/email/change", json={"email": NEW, "password": "x"}).status_code == 403
    assert client.post("/api/parent/email/confirm", json={"code": "123456"}).status_code == 403
    start_change(parent)
    # a code meant for changing the email can't confirm a sign-up or reset a password
    code = mailer.last_code(NEW)
    assert anon.post("/api/verify", json={"email": NEW, "code": code}).status_code == 400
    assert anon.post("/api/password/reset", json={
        "email": EMAIL, "code": code, "password": "a brand new one", "password_confirm": "a brand new one",
    }).status_code == 400
    off = FakeMailer()
    off.configured = False
    c = TestClient(create_app(settings, mailer=off))
    assert parent_login(c).status_code == 200
    assert c.post("/api/parent/email/change", json={"email": NEW, "password": PASSWORD}).status_code == 503


def test_rounds_finished_in_the_same_second_keep_their_order(parent, client, settings):
    """Round ids break the tie, so "latest" is the last round played, not an arbitrary one."""
    first = play_round(client, ("A", "A", "A", "A"))
    second = play_round(client, ("A", "C", "A", "B"))
    conn = sqlite3.connect(settings.db_path)
    conn.execute("UPDATE rounds SET finished_at = '2026-12-24T10:00:00+00:00'")  # identical timestamps
    conn.commit()
    conn.close()
    [kid] = parent.get("/api/parent/children").json()
    assert kid["latest_round"]["round_id"] == second
    assert [h["round_id"] for h in client.get("/api/progress").json()["history"]] == [first, second]
