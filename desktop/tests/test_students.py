import json
import sqlite3

from fastapi.testclient import TestClient

from owlmate_local import db
from owlmate_local.app import create_app

from .conftest import PASSWORD, STUDENT, FakeMailer, backdate_codes, register, sign_up

CH = "g6-social-science-ch01"
EMAIL = STUDENT["email"]


def login(client, email=EMAIL, password=PASSWORD):
    return client.post("/api/session", json={"email": email, "password": password})


def test_practice_needs_login(anon):
    for method, path in [
        ("get", "/api/me"), ("get", "/api/chapters"), ("get", "/api/progress"),
        ("post", "/api/rounds"), ("get", "/api/rounds/1"), ("get", "/api/backups"),
    ]:
        assert getattr(anon, method)(path).status_code == 401, path


def test_registering_sends_a_code_and_does_not_log_in(anon, mailer):
    r = register(anon)
    assert r.status_code == 201 and r.json() == {"pending_verification": True, "email": EMAIL}
    assert anon.get("/api/me").status_code == 401
    [(to, subject, body)] = mailer.sent
    assert to == EMAIL and "verification code" in subject and "Aarav" in body
    assert mailer.last_code(EMAIL) in body and PASSWORD not in body
    assert login(anon).status_code == 403  # can't log in until the email is confirmed


def test_confirming_the_code_logs_in_and_returns_the_profile(anon, mailer):
    register(anon, email="Aarav@Example.com ")  # case and spaces don't matter
    r = anon.post("/api/verify", json={"email": EMAIL, "code": mailer.last_code(EMAIL)})
    assert r.status_code == 200
    me = r.json()
    assert me["email"] == EMAIL and me["first_name"] == "Aarav" and me["board_name"] == "CBSE"
    assert "password" not in json.dumps(me)
    assert anon.get("/api/me").json()["id"] == me["id"]
    # a code only works once
    assert anon.post("/api/verify", json={"email": EMAIL, "code": mailer.last_code(EMAIL)}).status_code == 400


def test_optional_fields_can_be_left_out(anon, mailer):
    me = sign_up(anon, mailer, section="", date_of_birth="", parent_email="")
    assert (me["section"], me["date_of_birth"], me["parent_email"]) == (None, None, None)


def test_registration_errors_are_per_field(anon, mailer):
    r = register(anon, first_name=" ", school="", grade="13", board="XYZ", email="nope",
                 date_of_birth="2999-01-01", parent_email="bad", section="<b>", password="short",
                 password_confirm="short")
    assert r.status_code == 422
    assert set(r.json()["detail"]["fields"]) == {
        "first_name", "school", "grade", "board", "email", "date_of_birth", "parent_email",
        "section", "password",
    }
    assert set(register(anon, password_confirm="different one").json()["detail"]["fields"]) == {"password_confirm"}
    assert set(register(anon, email="a@b.co", password="a@b.co", password_confirm="a@b.co").json()["detail"]["fields"]) == {"password"}
    assert set(register(anon, email="").json()["detail"]["fields"]) == {"email"}
    assert mailer.sent == []  # nothing is emailed for an invalid form


def test_password_and_code_are_stored_hashed(client, anon, mailer, settings):
    register(anon, email="riya@example.com")
    code = mailer.last_code("riya@example.com")
    conn = sqlite3.connect(settings.db_path)
    stored = " ".join(str(v) for row in conn.execute(
        "SELECT password_hash FROM students UNION ALL SELECT code_hash || salt FROM email_codes") for v in row)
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
    assert r.status_code == 429 and "wait" in r.json()["detail"]
    assert len(mailer.sent) == 1
    backdate_codes(settings)
    assert anon.post("/api/verify/resend", json={"email": EMAIL}).status_code == 200
    second = mailer.last_code(EMAIL)
    if second != first:  # (1 in a million they match)
        assert anon.post("/api/verify", json={"email": EMAIL, "code": first}).status_code == 400
    assert anon.post("/api/verify", json={"email": EMAIL, "code": second}).status_code == 200


def test_resend_for_unknown_email_looks_the_same_and_sends_nothing(anon, mailer):
    assert anon.post("/api/verify/resend", json={"email": "nobody@example.com"}).json() == {"ok": True}
    assert mailer.sent == []


def test_registering_again_before_confirming_replaces_the_details(anon, mailer, settings):
    register(anon, first_name="Typo", password="first password", password_confirm="first password")
    r = register(anon, first_name="Aarav")
    assert r.status_code == 201 and len(mailer.sent) == 1  # no second email inside the minute
    sign_up_code = mailer.last_code(EMAIL)
    assert anon.post("/api/verify", json={"email": EMAIL, "code": sign_up_code}).json()["first_name"] == "Aarav"
    anon.delete("/api/session")
    assert login(anon, password="first password").status_code == 401
    assert login(anon).status_code == 200


def test_cannot_register_a_confirmed_email_again(client, anon):
    r = register(anon, first_name="Someone else")
    assert r.status_code == 409 and "already registered" in r.json()["detail"]["fields"]["email"]
    anon.delete("/api/session")
    assert login(anon).status_code == 200 and anon.get("/api/me").json()["first_name"] == "Aarav"


def test_login_and_logout(app, client):
    assert client.delete("/api/session").status_code == 204
    assert client.get("/api/me").status_code == 401  # logged out

    other = TestClient(app)
    r = login(other, email=" AARAV@example.com ")
    assert r.status_code == 200 and r.json()["email"] == EMAIL
    assert other.get("/api/me").json()["first_name"] == "Aarav"
    assert other.delete("/api/session").status_code == 204
    assert other.get("/api/me").status_code == 401


def test_wrong_password_and_unknown_email_look_the_same(app, client):
    other = TestClient(app)
    a = login(other, password="wrong password")
    b = login(other, email="nobody@example.com")
    assert a.status_code == b.status_code == 401 and a.json() == b.json()
    assert other.get("/api/me").status_code == 401


def test_too_many_wrong_passwords_lock_for_a_while(app, client):
    other = TestClient(app)
    for _ in range(5):
        assert login(other, password="nope nope nope").status_code == 401
    r = login(other)
    assert r.status_code == 429 and "Try again" in r.json()["detail"]


def test_logging_in_before_confirming_asks_to_confirm(anon, mailer, settings):
    register(anon)
    backdate_codes(settings)
    r = login(anon)
    assert r.status_code == 403
    d = r.json()["detail"]
    assert d["code"] == "unverified" and d["email"] == EMAIL
    assert len(mailer.sent) == 2  # a fresh code went out
    assert anon.post("/api/verify", json={"email": EMAIL, "code": mailer.last_code(EMAIL)}).status_code == 200
    assert login(anon, password="wrong password").status_code == 401  # wrong password never reveals state


def test_forgot_and_reset_password(app, client, mailer, settings):
    other = TestClient(app)
    assert login(other).status_code == 200  # a second logged-in browser
    assert other.post("/api/password/forgot", json={"email": "nobody@example.com"}).json() == {"ok": True}
    assert len(mailer.sent) == 1  # only the original verification email

    backdate_codes(settings)
    assert other.post("/api/password/forgot", json={"email": EMAIL}).json() == {"ok": True}
    code = mailer.last_code(EMAIL)
    assert "reset code" in mailer.sent[-1][1]

    reset = {"email": EMAIL, "code": code, "password": "a brand new one", "password_confirm": "a brand new one"}
    assert other.post("/api/password/reset", json={**reset, "password": "short", "password_confirm": "short"}).status_code == 422
    assert other.post("/api/password/reset", json={**reset, "password_confirm": "different"}).status_code == 422
    bad = "000000" if code != "000000" else "111111"
    assert other.post("/api/password/reset", json={**reset, "code": bad}).status_code == 400
    assert other.post("/api/password/reset", json=reset).status_code == 200
    assert other.post("/api/password/reset", json=reset).status_code == 400  # code used up

    assert client.get("/api/me").status_code == 401  # everyone was logged out
    assert login(other).status_code == 401
    assert login(other, password="a brand new one").status_code == 200


def test_reset_code_cannot_confirm_an_email_and_vice_versa(anon, mailer, settings):
    register(anon)
    code = mailer.last_code(EMAIL)
    assert anon.post("/api/password/reset", json={
        "email": EMAIL, "code": code, "password": "a brand new one", "password_confirm": "a brand new one",
    }).status_code == 400  # not confirmed yet, so no reset
    assert anon.post("/api/verify", json={"email": EMAIL, "code": code}).status_code == 200


def test_email_must_be_set_up_before_registering(settings):
    unconfigured = FakeMailer()
    unconfigured.configured = False
    client = TestClient(create_app(settings, mailer=unconfigured))
    assert client.get("/api/health").json()["email_configured"] is False
    r = register(client)
    assert r.status_code == 503 and "Email isn't set up" in r.json()["detail"]
    assert client.post("/api/password/forgot", json={"email": EMAIL}).status_code == 503


def test_mail_failure_is_reported_without_secrets(anon, mailer):
    mailer.fail = True
    r = register(anon)
    assert r.status_code == 502 and "config.env" in r.json()["detail"]
    mailer.fail = False
    assert anon.post("/api/verify/resend", json={"email": EMAIL}).status_code in (200, 429)


def test_students_only_see_their_own_rounds(app, client, mailer):
    r = client.post("/api/rounds", json={"chapter_key": CH}).json()
    q = r["questions"][0]["id"]
    client.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": q, "chosen": "A"})
    client.post(f"/api/rounds/{r['round_id']}/finish")

    sibling = TestClient(app)
    sign_up(sibling, mailer, email="riya@example.com", first_name="Riya")
    assert sibling.get(f"/api/rounds/{r['round_id']}").status_code == 404
    assert sibling.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": q, "chosen": "B"}).status_code == 404
    assert sibling.post("/api/rounds", json={"kind": "retry_wrong", "from_round_id": r["round_id"]}).status_code == 404
    p = sibling.get("/api/progress").json()
    assert p["answers"] == 0 and p["chapters"][0]["rounds"] == 0
    assert client.get("/api/progress").json()["answers"] == 1


def test_chapters_follow_the_students_grade(anon, mailer):
    sign_up(anon, mailer, grade="7")
    assert anon.get("/api/chapters").json() == []
    assert anon.get("/api/progress").json()["chapters"] == []


def test_rounds_from_before_students_go_to_the_first_confirmed_student(settings, mailer):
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

    app = create_app(settings, mailer=mailer)  # migrates to v2
    unconfirmed = TestClient(app)
    register(unconfirmed, email="typo@example.com")  # never confirmed: must not get the old rounds
    first = TestClient(app)
    sign_up(first, mailer)
    assert first.get("/api/progress").json()["chapters"][0]["rounds"] == 1
    second = TestClient(app)
    sign_up(second, mailer, email="riya@example.com", first_name="Riya")
    assert second.get("/api/progress").json()["chapters"][0]["rounds"] == 0


def test_upgrading_a_pin_database_backs_it_up_and_hands_rounds_to_the_first_confirmed_student(settings, mailer):
    # A database made by the earlier PIN-based version (schema v2): one student, a session, a round.
    settings.db_path.parent.mkdir(parents=True)
    conn = sqlite3.connect(settings.db_path)
    conn.executescript(db.MIGRATIONS[0])
    conn.executescript(db.MIGRATIONS[1])
    conn.execute("PRAGMA user_version = 2")
    conn.execute(
        "INSERT INTO students (first_name, last_name, school, board, grade, pin_hash, created_at)"
        " VALUES ('Old', 'Pin', 'School', 'CBSE', 6, 'pbkdf2_sha256$1$00$00', '2026-12-24T10:00:00+00:00')"
    )
    conn.execute("INSERT INTO sessions VALUES ('abc', 1, '2026-12-24T10:00:00+00:00')")
    conn.execute(
        "INSERT INTO rounds (chapter_key, kind, question_ids, started_at, student_id)"
        " VALUES (?, 'chapter', ?, '2026-12-24T10:00:00+00:00', 1)",
        (CH, json.dumps(["g6-ss-ch01-mcq-001"])),
    )
    conn.commit()
    conn.close()

    app = create_app(settings, mailer=mailer)  # upgrades to v3
    backups = list(settings.db_path.parent.glob("owlmate.db.before-v3-*.bak"))
    assert len(backups) == 1
    old = sqlite3.connect(backups[0])
    assert old.execute("SELECT first_name FROM students").fetchone() == ("Old",)  # the copy is untouched
    old.close()

    conn = sqlite3.connect(settings.db_path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == len(db.MIGRATIONS)
    assert conn.execute("SELECT COUNT(*) FROM students").fetchone()[0] == 0
    assert conn.execute("SELECT student_id FROM rounds").fetchone() == (None,)
    conn.close()

    c = TestClient(app)
    sign_up(c, mailer)
    assert c.get("/api/progress").json()["chapters"][0]["rounds"] == 0  # the round was never finished
    conn = sqlite3.connect(settings.db_path)
    assert conn.execute("SELECT student_id FROM rounds").fetchone() == (1,)
    conn.close()
