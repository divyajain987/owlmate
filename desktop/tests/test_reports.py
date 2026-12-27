"""A student's report about a question: the context the owner gets, the notices and email, and what
accepting or rejecting does to the question bank."""

import sqlite3
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from owlmate_local import db

from .conftest import CHILD, CHILD_PASSWORD, ADMIN_EMAIL, add_child, sign_up
from .test_calendar import CH
from .test_practice import SS1, SS2, rich, start  # noqa: F401  (rich is a fixture)

QID = "g6-ss-ch01-mcq-001"
HARD = "g6-ss-ch02-mcq-005"


def report(c, qid=QID, text="The answer should be B, the book says so.", **extra):
    return c.post(f"/api/questions/{qid}/report", json={"text": text, **extra})


def only(admin, status="open"):
    [r] = admin.get(f"/api/admin/reports?status={status}").json()
    return r


def owner_mails(mailer):
    return [m for m in mailer.sent if m[0] == ADMIN_EMAIL]


# ---- the context the owner gets -------------------------------------------------------------------------

def test_a_report_carries_who_what_and_how_they_were_practising(rich, client, admin):
    r = start(client, chapter_keys=[SS1, SS2], difficulty="hard").json()
    qid = r["questions"][0]["id"]
    assert report(client, qid, "Not in our book.", round_id=r["round_id"]).status_code == 201
    ctx = only(admin)["context"]
    assert ctx["student"] == {"first_name": "Aarav", "last_name": "Test", "grade": 6, "section": "B",
                              "school": "Test Public School", "board": "CBSE", "board_name": ctx["student"]["board_name"]}
    assert "CBSE" in ctx["student"]["board_name"]
    q = ctx["question"]
    assert q["id"] == qid and q["subject"] == "social-science" and q["subject_name"] == "Social Science"
    assert q["chapter_no"] == 2 and q["chapter_title"] == "Second Chapter" and q["difficulty"] == "hard"
    p = ctx["practice"]
    assert p["kind"] == "Chosen topics" and p["difficulty_selected"] == "hard" and p["round_id"] == r["round_id"]
    assert p["topics_selected"] == ["Test Chapter", "Second Chapter"] and p["answer_given"] is None


def test_the_students_answer_in_that_round_is_included(rich, client, admin):
    r = start(client, chapter_keys=[SS2]).json()
    qid = r["questions"][0]["id"]
    client.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": qid, "chosen": "B"})
    report(client, qid, round_id=r["round_id"])
    p = only(admin)["context"]["practice"]
    assert p["answer_given"] == "B" and p["answer_was_right"] is False and p["kind"] == "A whole chapter"
    assert p["difficulty_selected"] == "any"


@pytest.mark.parametrize("round_id", [None, 999])
def test_no_or_wrong_round_means_no_practice_details_but_still_works(rich, client, admin, round_id):
    extra = {} if round_id is None else {"round_id": round_id}
    assert report(client, **extra).status_code == 201
    r = only(admin)
    assert r["context"]["practice"] is None and r["context"]["question"]["id"] == QID


def test_another_students_round_is_not_used(rich, app, client, parent, admin):
    mine = start(client, chapter_keys=[SS1]).json()
    add_child(parent, first_name="Meera", username="meera")
    meera = TestClient(app)
    meera.post("/api/session/child", json={"username": "meera", "password": CHILD_PASSWORD})
    report(meera, QID, round_id=mine["round_id"])
    assert only(admin)["context"]["practice"] is None


def test_an_exam_syllabus_that_covers_the_question_is_included(rich, client, parent, admin):
    soon = (date.today() + timedelta(days=10)).isoformat()   # this app's clock is the real one here
    base = {"kind": "exam", "start_date": soon, "end_date": soon}
    parent.post("/api/parent/calendar/events", json={**base, "title": "Half-yearly SS", "subject": "social-science",
                                                     "chapter_keys": [CH], "syllabus_text": "Test Chapter, Rivers"})
    parent.post("/api/parent/calendar/events", json={**base, "title": "Other exam", "subject": "maths"})
    report(client)
    exams = only(admin)["context"]["exams"]
    assert [e["title"] for e in exams] == ["Half-yearly SS"] and exams[0]["syllabus"] == "Test Chapter, Rivers"


def test_marking_out_of_syllabus_files_a_full_report_once(rich, client, admin):
    r = start(client, chapter_keys=[SS1]).json()
    for _ in range(2):
        client.put(f"/api/questions/{QID}/marks/out_of_syllabus?round_id={r['round_id']}")
    one = only(admin)
    assert one["kind"] == "out_of_syllabus" and one["text"] == "" and one["context"]["practice"]["round_id"] == r["round_id"]


# ---- notices and email -----------------------------------------------------------------------------------

def test_the_owner_and_the_student_are_told(rich, client, admin, mailer):
    report(client, text="The answer key is wrong.")
    [n] = admin.get("/api/notices").json()
    assert n["kind"] == "report_received" and "Aarav (Grade 6, Test Public School)" in n["title"] and "looks incorrect" in n["title"]
    for part in ["Student: Aarav Test, Grade 6-B, Test Public School", "Social Science, chapter 1", "What they said: The answer key is wrong."]:
        assert part in n["body"]
    [mine] = client.get("/api/notices").json()
    assert mine["kind"] == "report_sent" and "Thank you" in mine["body"]
    assert client.post(f"/api/notices/{mine['id']}/read").status_code == 200 and client.get("/api/notices").json() == []
    assert admin.post("/api/notices/read-all").status_code == 200 and admin.get("/api/notices").json() == []


def test_notices_stay_private(rich, app, client, parent, admin, anon, mailer):
    report(client)
    add_child(parent, first_name="Meera", username="meera")
    meera = TestClient(app)
    meera.post("/api/session/child", json={"username": "meera", "password": CHILD_PASSWORD})
    assert meera.get("/api/notices").json() == []
    [theirs] = client.get("/api/notices").json()
    assert meera.post(f"/api/notices/{theirs['id']}/read").status_code == 404
    [owners] = admin.get("/api/notices").json()
    assert client.post(f"/api/notices/{owners['id']}/read").status_code == 404
    assert parent.get("/api/notices").json() == [] and anon.get("/api/notices").status_code == 401  # a parent has their own notices
    assert parent.post(f"/api/notices/{owners['id']}/read").status_code == 404


def test_the_owner_gets_an_email_with_the_details(rich, client, admin, mailer, settings):
    report(client, text="Not in the book we use.")
    [(to, subject, body)] = owner_mails(mailer)
    assert "Aarav (Grade 6, Test Public School)" in subject
    assert "Student: Aarav Test, Grade 6-B, Test Public School" in body and "What they said: Not in the book we use." in body
    assert "http://owlmate.test/admin/reports/" in body


def test_a_failing_mailbox_never_blocks_a_report(rich, client, admin, mailer):
    mailer.fail = True
    assert report(client).status_code == 201
    assert len(admin.get("/api/admin/reports").json()) == 1 and len(admin.get("/api/notices").json()) == 1
    assert owner_mails(mailer) == []


def test_other_marks_send_no_email_but_out_of_syllabus_does(rich, client, admin, mailer):
    for m in ["important", "revisit", "favourite", "dont_know"]:
        client.put(f"/api/questions/{QID}/marks/{m}")
    assert owner_mails(mailer) == []
    client.put(f"/api/questions/{QID}/marks/out_of_syllabus")
    assert len(owner_mails(mailer)) == 1


def test_emails_to_the_owner_are_limited_to_five_an_hour(rich, client, admin, mailer, settings):
    ids = [f"g6-ss-ch02-mcq-{n:03d}" for n in range(1, 7)]
    for qid in ids:
        assert report(client, qid, f"Problem with {qid}").status_code == 201
    assert len(owner_mails(mailer)) == 5                              # the sixth is held back
    assert len(admin.get("/api/admin/reports").json()) == 6           # but nothing is lost in the app
    conn = sqlite3.connect(settings.db_path)
    conn.execute("UPDATE notices SET emailed_at = '2020-01-01T00:00:00+00:00' WHERE emailed_at IS NOT NULL")
    conn.commit()
    conn.close()
    report(client, "g6-ss-ch01-mcq-002", "One more")
    last = owner_mails(mailer)[-1][2]
    assert len(owner_mails(mailer)) == 6 and "earlier report(s) are waiting too" in last


# ---- accepting and rejecting ----------------------------------------------------------------------------

def count(c, key=SS2):
    return next(x for x in c.get("/api/chapters").json() if x["key"] == key)["practice_count"]


def test_accepting_takes_the_question_out_of_practice_and_tells_the_student(rich, client, admin):
    qid = "g6-ss-ch02-mcq-001"
    report(client, qid, "The answer is wrong.")
    rid = only(admin)["id"]
    assert count(client) == 6
    done = admin.post(f"/api/admin/reports/{rid}/decide", json={"decision": "accepted", "note": "Good catch."}).json()
    assert done["status"] == "resolved" and done["decision"] == "accepted" and done["withheld"] is True
    assert "Taken out of practice" in done["action"] and done["owner_note"] == "Good catch."
    assert count(client) == 5
    r = start(client, chapter_keys=[SS2]).json()
    assert qid not in [x["id"] for x in r["questions"]] and len(r["questions"]) == 5
    notes = {n["kind"]: n for n in client.get("/api/notices").json()}
    assert "accepted your report" in notes["report_decided"]["title"] and "taken out of practice" in notes["report_decided"]["body"]
    assert "Good catch." in notes["report_decided"]["body"]
    assert admin.get("/api/admin/reports?status=accepted").json()[0]["id"] == rid


def test_rejecting_keeps_the_question_and_says_why(rich, client, admin):
    qid = "g6-ss-ch02-mcq-002"
    report(client, qid, "I don't think so.")
    rid = only(admin)["id"]
    done = admin.post(f"/api/admin/reports/{rid}/decide", json={"decision": "rejected", "note": "It is in the book, page 12."}).json()
    assert done["decision"] == "rejected" and done["withheld"] is False and count(client) == 6
    body = next(n for n in client.get("/api/notices").json() if n["kind"] == "report_decided")
    assert "fine as it is" in body["body"] and "page 12" in body["body"]


def test_accepting_out_of_syllabus_works_the_same_way(rich, client, admin):
    client.put("/api/questions/g6-ss-ch02-mcq-003/marks/out_of_syllabus")
    done = admin.post(f"/api/admin/reports/{only(admin)['id']}/decide", json={"decision": "accepted"}).json()
    assert "outside the syllabus" in done["action"] and count(client) == 5


def test_other_students_reports_about_it_are_closed_together(rich, app, client, parent, admin):
    qid = "g6-ss-ch02-mcq-004"
    report(client, qid, "Wrong answer.")
    add_child(parent, first_name="Meera", username="meera")
    meera = TestClient(app)
    meera.post("/api/session/child", json={"username": "meera", "password": CHILD_PASSWORD})
    report(meera, qid, "Also wrong, I think.")
    report(meera, "g6-ss-ch02-mcq-005", "A different question.")
    first = admin.get("/api/admin/reports").json()
    target = next(r for r in first if r["question"]["id"] == qid and r["reporter"]["first_name"] == "Aarav")
    assert target["open_for_question"] == 2
    admin.post(f"/api/admin/reports/{target['id']}/decide", json={"decision": "accepted"})
    still_open = admin.get("/api/admin/reports").json()
    assert [r["question"]["id"] for r in still_open] == ["g6-ss-ch02-mcq-005"]          # the other one stays open
    assert len(admin.get("/api/admin/reports?status=accepted").json()) == 2
    assert any(n["kind"] == "report_decided" for n in meera.get("/api/notices").json())


def test_a_report_of_the_other_kind_is_not_closed_by_mistake(rich, client, admin):
    qid = "g6-ss-ch02-mcq-001"
    report(client, qid, "Wrong answer.")
    client.put(f"/api/questions/{qid}/marks/out_of_syllabus")
    inc = next(r for r in admin.get("/api/admin/reports").json() if r["kind"] == "incorrect")
    admin.post(f"/api/admin/reports/{inc['id']}/decide", json={"decision": "accepted"})
    assert [r["kind"] for r in admin.get("/api/admin/reports").json()] == ["out_of_syllabus"]


def test_editing_the_question_puts_it_back(rich, client, admin, settings):
    qid = "g6-ss-ch02-mcq-001"
    report(client, qid)
    admin.post(f"/api/admin/reports/{only(admin)['id']}/decide", json={"decision": "accepted"})
    assert count(client) == 5
    conn = sqlite3.connect(settings.db_path)
    conn.execute("UPDATE question_withheld SET content_hash = 'an older version of the text'")  # as if it was edited since
    conn.commit()
    conn.close()
    assert count(client) == 6


def test_the_owner_can_put_a_question_back(rich, client, admin, parent):
    qid = "g6-ss-ch02-mcq-001"
    report(client, qid)
    admin.post(f"/api/admin/reports/{only(admin, 'open')['id']}/decide", json={"decision": "accepted"})
    assert admin.post(f"/api/admin/withheld/{qid}/release").json() == {"ok": True} and count(client) == 6
    assert admin.post(f"/api/admin/withheld/{qid}/release").status_code == 404
    assert parent.post(f"/api/admin/withheld/{qid}/release").status_code == 403
    assert admin.get("/api/admin/reports?status=accepted").json()[0]["withheld"] is False


def test_deciding_rules(rich, client, parent, admin, anon):
    report(client)
    rid = only(admin)["id"]
    assert admin.post(f"/api/admin/reports/{rid}/decide", json={"decision": "maybe"}).status_code == 422
    assert client.post(f"/api/admin/reports/{rid}/decide", json={"decision": "accepted"}).status_code == 403
    assert parent.post(f"/api/admin/reports/{rid}/decide", json={"decision": "accepted"}).status_code == 403
    assert anon.post(f"/api/admin/reports/{rid}/decide", json={"decision": "accepted"}).status_code == 401
    assert admin.post(f"/api/admin/reports/{rid}/decide", json={"decision": "rejected"}).status_code == 200
    assert admin.post(f"/api/admin/reports/{rid}/decide", json={"decision": "accepted"}).status_code == 409


def test_reports_from_before_decisions_existed_show_as_earlier(rich, client, admin, settings):
    report(client)
    conn = sqlite3.connect(settings.db_path)
    conn.execute("UPDATE question_feedback SET status = 'resolved', resolved_at = 'then'")
    conn.commit()
    conn.close()
    assert admin.get("/api/admin/reports").json() == [] and len(admin.get("/api/admin/reports?status=earlier").json()) == 1
    assert len(admin.get("/api/admin/reports?status=resolved").json()) == 1


def test_removing_a_child_removes_their_reports_and_notices(rich, client, parent, admin, settings):
    report(client)
    [kid] = parent.get("/api/parent/children").json()
    from .conftest import PASSWORD
    parent.post(f"/api/parent/children/{kid['id']}/delete", json={"parent_password": PASSWORD, "confirm_name": kid["first_name"]})
    conn = sqlite3.connect(settings.db_path)
    assert conn.execute("SELECT COUNT(*) FROM question_feedback").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM notices").fetchone()[0] == 0
    conn.close()


def test_upgrading_from_v12_keeps_existing_reports(tmp_path):
    path = tmp_path / "old.db"
    raw = sqlite3.connect(path)
    for i, step in enumerate(db.MIGRATIONS[:12], 1):
        raw.executescript(step)
        raw.execute(f"PRAGMA user_version = {i}")
    raw.execute("INSERT INTO parents (email, email_verified_at, password_hash, first_name, last_name, created_at) VALUES ('a@b.co','x','h','P','T','now')")
    raw.execute("INSERT INTO students (first_name, last_name, school, board, grade, parent_id, created_at) VALUES ('A','T','S','CBSE',6,1,'now')")
    raw.execute("INSERT INTO question_feedback (student_id, question_id, content_hash, kind, text, created_at) VALUES (1,'q','h','incorrect','old report','now')")
    raw.commit()
    raw.close()
    assert db.migrate(path) == len(db.MIGRATIONS)
    conn = db.connect(path)
    assert tuple(conn.execute("SELECT text, context, decision, action FROM question_feedback").fetchone()) == ("old report", None, None, None)
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    conn.close()
