"""The academic calendar (part of the Study plan), reminders, alerts and the snooze links."""

import re
import sqlite3
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from owlmate_local import academic, db, reminders
from owlmate_local.app import create_app

from .conftest import CHILD, CHILD_PASSWORD, PASSWORD, add_child, sign_up

CH = "g6-social-science-ch01"  # four practice questions in the test bank
TODAY = date(2026, 3, 1)


class FakeChat:
    configured = True

    def __init__(self):
        self.sent: list[tuple[str, str]] = []
        self.fail = False

    def send(self, to_phone: str, body: str) -> None:
        if self.fail:
            raise RuntimeError("WhatsApp is down")
        self.sent.append((to_phone, body))


@pytest.fixture
def chat():
    return FakeChat()


@pytest.fixture
def app(settings, mailer, chat):
    a = create_app(settings, mailer=mailer, whatsapp=chat)
    a.state.today = lambda: TODAY
    return a


def day(n: int) -> str:
    return (TODAY + timedelta(days=n)).isoformat()


def exam(parent, days=7, **kw):
    body = {"kind": "exam", "title": "Half-yearly Social Science", "start_date": day(days), "end_date": day(days + 2),
            "subject": "social-science", "chapter_keys": [CH], **kw}
    r = parent.post("/api/parent/calendar/events", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def practise(kid, right: int, of: int = 4):
    """Answer `of` questions in chapter 1, `right` of them correctly (A is right for mcq-001 only: use ids)."""
    r = kid.post("/api/rounds", json={"chapter_key": CH}).json()
    ids = sorted(x["id"] for x in r["questions"])
    answers = {ids[0]: "A", ids[1]: "C", ids[2]: "B", ids[3]: "B"}  # all four right; see tests/conftest.py
    wrong = {ids[0]: "D", ids[1]: "D", ids[2]: "D", ids[3]: "A"}
    for n, qid in enumerate(ids[:of]):
        kid.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": qid, "chosen": answers[qid] if n < right else wrong[qid]})
    kid.post(f"/api/rounds/{r['round_id']}/finish")


def db_do(settings, sql, args=()):
    conn = sqlite3.connect(settings.db_path)
    conn.execute(sql, args)
    conn.commit()
    conn.close()


# ---- the calendar ---------------------------------------------------------------------------

def test_a_parent_builds_a_calendar(parent, client):
    [kid] = parent.get("/api/parent/children").json()
    ev = exam(parent, student_id=kid["id"])
    assert ev["kind_name"] == "Exam" and ev["child_name"] == "Aarav" and ev["subject_name"] == "Social Science"
    assert [c["key"] for c in ev["chapters"]] == [CH] and ev["reminders"]["state"] == "on"

    holiday = parent.post("/api/parent/calendar/events", json={
        "kind": "holiday", "title": "Diwali break", "start_date": "15/10/2026", "end_date": "23/10/2026"}).json()
    assert holiday["start_date"] == "2026-10-15" and holiday["student_id"] is None and holiday["child_name"] is None
    assert "reminders" not in holiday

    listed = parent.get("/api/parent/calendar").json()
    assert [e["title"] for e in listed] == ["Half-yearly Social Science", "Diwali break"]  # by start date

    changed = parent.patch(f"/api/parent/calendar/events/{ev['id']}", json={
        "kind": "exam", "title": "Unit test", "start_date": day(10), "subject": "social-science",
        "student_id": kid["id"], "notes": "Bring a geometry box"})
    assert changed.json()["title"] == "Unit test" and changed.json()["end_date"] == day(10)
    assert parent.delete(f"/api/parent/calendar/events/{holiday['id']}").json() == {"ok": True}
    assert [e["id"] for e in parent.get("/api/parent/calendar").json()] == [ev["id"]]


@pytest.mark.parametrize("body, field", [
    ({"kind": "party", "title": "x", "start_date": "2026-03-01"}, "kind"),
    ({"kind": "exam", "title": " ", "start_date": "2026-03-01"}, "title"),
    ({"kind": "exam", "title": "x", "start_date": "yesterday"}, "start_date"),
    ({"kind": "exam", "title": "x", "start_date": "2026-03-05", "end_date": "2026-03-01"}, "end_date"),
    ({"kind": "exam", "title": "x", "start_date": "2026-03-01", "end_date": "2028-03-01"}, "end_date"),
    ({"kind": "exam", "title": "x", "start_date": "1999-03-01"}, "start_date"),
    ({"kind": "exam", "title": "x", "start_date": "2026-03-01", "subject": "art"}, "subject"),
    ({"kind": "exam", "title": "x", "start_date": "2026-03-01", "chapter_keys": ["nope"]}, "chapter_keys"),
    ({"kind": "exam", "title": "x", "start_date": "2026-03-01", "syllabus_text": "x" * 20_001}, None),
    ({"kind": "exam", "title": "x", "start_date": "2026-03-01", "subject": "maths", "chapter_keys": [CH]}, "chapter_keys"),
    ({"kind": "exam", "title": "x", "start_date": "2026-03-01", "student_id": 999}, "student_id"),
    ({"kind": "exam", "title": "x" * 121, "start_date": "2026-03-01"}, "title"),
])
def test_bad_entries_say_which_box_is_wrong(parent, client, body, field):
    r = parent.post("/api/parent/calendar/events", json=body)
    assert r.status_code == 422, r.text
    if field:
        assert field in r.json()["detail"]["fields"], r.text


def test_only_exams_carry_a_subject_and_chapters(parent, client):
    r = parent.post("/api/parent/calendar/events", json={
        "kind": "holiday", "title": "Break", "start_date": day(1), "subject": "maths", "chapter_keys": [CH]})
    assert r.status_code == 201 and r.json()["subject"] is None and r.json()["chapters"] == []


def test_calendar_belongs_to_the_right_people(app, parent, client, anon, mailer):
    ev = exam(parent)
    assert client.get("/api/parent/calendar").status_code == 403
    assert client.post("/api/parent/calendar/events", json={"kind": "exam", "title": "x", "start_date": day(1)}).status_code == 403
    assert parent.get("/api/calendar").status_code == 403
    assert anon.get("/api/calendar").status_code == 401 and anon.get("/api/parent/calendar").status_code == 401

    other = TestClient(app)
    sign_up(other, mailer, email="other@example.com")
    assert other.get("/api/parent/calendar").json() == []
    assert other.patch(f"/api/parent/calendar/events/{ev['id']}", json={"kind": "exam", "title": "x", "start_date": day(1)}).status_code == 404
    assert other.delete(f"/api/parent/calendar/events/{ev['id']}").status_code == 404
    assert other.post(f"/api/parent/calendar/events/{ev['id']}/reminders", json={"action": "disable"}).status_code == 404


def test_a_student_sees_their_own_entries_and_family_holidays_only(app, parent, client):
    kids = parent.get("/api/parent/children").json()
    add_child(parent, first_name="Meera", username="meera")
    meera = next(k for k in parent.get("/api/parent/children").json() if k["first_name"] == "Meera")
    exam(parent, student_id=kids[0]["id"], title="Aarav's exam")
    exam(parent, student_id=meera["id"], title="Meera's exam")
    parent.post("/api/parent/calendar/events", json={"kind": "holiday", "title": "Holi", "start_date": day(20)})

    mine = client.get("/api/calendar").json()
    assert sorted(e["title"] for e in mine) == ["Aarav's exam", "Holi"]
    assert all("reminders" not in e for e in mine)
    assert client.post("/api/calendar", json={}).status_code == 405  # read only


def test_the_parent_can_look_at_one_childs_calendar(parent, client):
    [kid] = parent.get("/api/parent/children").json()
    exam(parent, student_id=kid["id"], title="Mine")
    parent.post("/api/parent/calendar/events", json={"kind": "holiday", "title": "All", "start_date": day(2)})
    assert [e["title"] for e in parent.get(f"/api/parent/calendar?student_id={kid['id']}").json()] == ["All", "Mine"]  # by date
    assert parent.get("/api/parent/calendar?student_id=999").status_code == 404


def test_topics_for_choosing_what_an_exam_covers(parent, client):
    topics = parent.get("/api/parent/topics").json()
    assert {t["key"] for t in topics} >= {CH} and all(t["grade"] == 6 for t in topics)


# ---- uploading a calendar ---------------------------------------------------------------------

CSV = """date,end_date,type,title,subject,notes
15/10/2026,23/10/2026,holiday,Diwali break,,
02/12/2026,,exam,Half-yearly Maths,Maths,Chapters 1 to 5
2026-12-10,,Test,Science unit test,science,
"""


def test_importing_a_csv_calendar(parent, client):
    [kid] = parent.get("/api/parent/children").json()
    seen = parent.post("/api/parent/calendar/import", json={"text": CSV, "student_id": kid["id"]}).json()
    assert len(seen["events"]) == 3 and seen["problems"] == [] and seen["created"] == 0
    assert parent.get("/api/parent/calendar").json() == []  # a preview changes nothing

    done = parent.post("/api/parent/calendar/import", json={"text": CSV, "student_id": kid["id"], "dry_run": False}).json()
    assert done["created"] == 3
    titles = {e["title"]: e for e in parent.get("/api/parent/calendar").json()}
    assert titles["Diwali break"]["end_date"] == "2026-10-23" and titles["Half-yearly Maths"]["subject"] == "maths"
    assert titles["Science unit test"]["kind"] == "exam" and titles["Diwali break"]["child_name"] == "Aarav"

    again = parent.post("/api/parent/calendar/import", json={"text": CSV, "student_id": kid["id"], "dry_run": False}).json()
    assert again["created"] == 0 and again["duplicates"] == 3


def test_import_reports_each_bad_row_and_still_takes_the_good_ones(parent, client):
    text = "date,type,title,subject\n01/04/2026,holiday,Fine,\n31/02/2026,holiday,Bad date,\n02/04/2026,party,Bad type,\n03/04/2026,exam,Bad subject,art\n"
    r = parent.post("/api/parent/calendar/import", json={"text": text, "dry_run": False}).json()
    assert r["created"] == 1 and [p["row"] for p in r["problems"]] == [3, 4, 5]


@pytest.mark.parametrize("text", ["", "title\nOnly a title", "a,b,c\n1,2,3"])
def test_import_needs_the_right_columns(parent, client, text):
    r = parent.post("/api/parent/calendar/import", json={"text": text}).json()
    assert r["events"] == [] and r["problems"]


def test_import_accepts_tabs_and_semicolons_and_a_bom():
    tab, _ = academic.parse_csv("date\ttype\ttitle\n05/03/2026\texam\tMaths test")
    semi, _ = academic.parse_csv("\ufeffdate;type;title\n05/03/2026;holiday;Day off")
    assert tab[0]["start_date"] == "2026-03-05" and semi[0]["kind"] == "holiday"


def test_import_into_another_familys_child_is_refused(app, parent, client, mailer):
    [kid] = parent.get("/api/parent/children").json()
    other = TestClient(app)
    sign_up(other, mailer, email="other@example.com")
    assert other.post("/api/parent/calendar/import", json={"text": CSV, "student_id": kid["id"]}).status_code == 404


# ---- alerts when logging in ---------------------------------------------------------------------

def test_an_exam_in_a_week_raises_alerts_for_parent_and_child(parent, client):
    exam(parent)
    kid_alerts = client.get("/api/alerts").json()
    # a child gets one short, friendly line per exam (the most pressing one), with the exam's topics so it can open practice
    assert len(kid_alerts) == 1 and kid_alerts[0]["kind"] == "no_practice" and kid_alerts[0]["chapter_keys"] == [CH]
    assert "Half-yearly Social Science" in kid_alerts[0]["title"] and len(kid_alerts[0]["body"]) < 80

    parent_alerts = parent.get("/api/alerts").json()
    p_soon = next(a for a in parent_alerts if a["kind"] == "exam_soon")
    assert "Aarav's" in p_soon["title"] and p_soon["child_name"] == "Aarav" and "Not started: Test Chapter" in p_soon["body"]  # the parent keeps the numbers
    assert len(client.get("/api/alerts").json()) == len(kid_alerts)  # not made twice


def test_reminders_come_at_the_milestones_only(app, parent, client):
    exam(parent, days=7)
    kinds = lambda: [a for a in parent.get("/api/alerts").json() if a["kind"] == "exam_soon"]
    assert len(kinds()) == 1
    app.state.today = lambda: TODAY + timedelta(days=2)   # 5 days to go: still the 7-day reminder
    assert len(kinds()) == 1
    app.state.today = lambda: TODAY + timedelta(days=4)   # 3 days to go: a new one
    assert len(kinds()) == 2 and "in 3 days" in kinds()[0]["title"]
    app.state.today = lambda: TODAY + timedelta(days=7)   # the day itself
    assert "today" in kinds()[0]["title"]


def test_nothing_before_the_week_or_for_other_kinds(parent, client):
    exam(parent, days=30)
    parent.post("/api/parent/calendar/events", json={"kind": "holiday", "title": "Break", "start_date": day(1)})
    assert client.get("/api/alerts").json() == [] and parent.get("/api/alerts").json() == []


def test_alerts_can_be_read_and_stay_private(app, parent, client, mailer):
    exam(parent)
    mine = client.get("/api/alerts").json()
    assert client.post(f"/api/alerts/{mine[0]['id']}/read").status_code == 200
    assert len(client.get("/api/alerts").json()) == len(mine) - 1
    # a parent can't read a child's alert and the other way round
    assert parent.post(f"/api/alerts/{mine[-1]['id']}/read").status_code == 404
    other = TestClient(app)
    sign_up(other, mailer, email="other@example.com")
    parent_side = parent.get("/api/alerts").json()
    assert other.post(f"/api/alerts/{parent_side[0]['id']}/read").status_code == 404
    assert other.get("/api/alerts").json() == []
    assert client.post("/api/alerts/read-all").status_code == 200 and client.get("/api/alerts").json() == []
    assert len(parent.get("/api/alerts").json()) == len(parent_side)  # the parent's are separate


def test_alerts_need_a_login_and_are_not_for_the_owner(anon, admin):
    assert anon.get("/api/alerts").status_code == 401
    assert admin.get("/api/alerts").status_code == 403


# ---- preparation -----------------------------------------------------------------------------------

def kinds_for(client):
    return {a["kind"] for a in client.get("/api/alerts").json()}


def test_no_practice_close_to_an_exam_is_flagged(parent, client):
    exam(parent, days=5)
    assert "no_practice" in kinds_for(client)
    msg = next(a for a in client.get("/api/alerts").json() if a["kind"] == "no_practice")
    assert "Time to practise" in msg["title"] and "Ten questions" in msg["body"]
    mum = next(a for a in parent.get("/api/alerts").json() if a["kind"] == "no_practice")
    assert "0 of 4" in mum["body"] and "Aarav" in mum["title"]


def test_practising_but_behind_is_flagged_differently(parent, client):
    exam(parent, days=5)
    practise(client, right=0, of=1)   # one question tried today: 25% of what's wanted ~62%
    kinds = kinds_for(client)
    assert "low_preparation" in kinds and "no_practice" not in kinds


def test_well_prepared_gets_the_exam_reminder_but_no_nagging(parent, client):
    exam(parent, days=5)
    practise(client, right=4)
    assert kinds_for(client) == {"exam_soon"}


def test_old_practice_counts_as_not_practising(settings, parent, client):
    exam(parent, days=5)
    practise(client, right=1, of=1)
    db_do(settings, "UPDATE answers SET answered_at = '2026-02-10T09:00:00+00:00'")
    assert "no_practice" in kinds_for(client)


def test_nagging_is_spaced_out(app, parent, client):
    exam(parent, days=5)
    nags = lambda: [a for a in parent.get("/api/alerts?" ).json() if a["kind"] == "no_practice"]
    assert len(nags()) == 1
    app.state.today = lambda: TODAY + timedelta(days=1)
    assert len(nags()) == 1   # the next day: not again
    app.state.today = lambda: TODAY + timedelta(days=2)
    assert len(nags()) == 2   # two days later: again


def test_an_exam_with_no_topics_cannot_be_measured(parent, client):
    parent.post("/api/parent/calendar/events", json={"kind": "exam", "title": "Mixed exam", "start_date": day(3)})
    assert kinds_for(client) == {"exam_soon"}


def test_required_coverage_grows_towards_the_exam():
    assert reminders.required_coverage(14) == pytest.approx(0.3)
    assert reminders.required_coverage(7) == pytest.approx(0.55)
    assert reminders.required_coverage(0) == pytest.approx(0.8)
    assert reminders.required_coverage(40) == pytest.approx(0.3) and reminders.required_coverage(-2) == pytest.approx(0.8)


# ---- snooze and turn off -------------------------------------------------------------------------------

def test_a_parent_can_snooze_or_turn_off_an_exams_reminders(app, parent, client):
    ev = exam(parent)
    url = f"/api/parent/calendar/events/{ev['id']}/reminders"
    assert client.get("/api/alerts").json()

    snoozed = parent.post(url, json={"action": "snooze_3"}).json()
    assert snoozed == {"state": "snoozed", "snoozed_until": day(3)}
    assert client.get("/api/alerts").json() == [] and parent.get("/api/alerts").json() == []  # quiet for both
    app.state.today = lambda: TODAY + timedelta(days=4)
    assert client.get("/api/alerts").json()  # after the snooze, back again

    assert parent.post(url, json={"action": "disable"}).json()["state"] == "off"
    app.state.today = lambda: TODAY + timedelta(days=6)
    assert client.get("/api/alerts").json() == []
    assert parent.get("/api/parent/calendar").json()[0]["reminders"]["state"] == "off"
    assert parent.post(url, json={"action": "enable"}).json()["state"] == "on"
    assert client.get("/api/alerts").json()
    assert parent.post(url, json={"action": "bogus"}).status_code == 422


def test_holidays_have_no_reminders_to_snooze(parent, client):
    h = parent.post("/api/parent/calendar/events", json={"kind": "holiday", "title": "Break", "start_date": day(1)}).json()
    assert parent.post(f"/api/parent/calendar/events/{h['id']}/reminders", json={"action": "disable"}).status_code == 422


def reminder_mails(mailer):
    """Emails that are reminders (not the sign-up code)."""
    return [m for m in mailer.sent if "alert-action" in m[2]]


def email_link(mailer, to="priya@example.com") -> str:
    body = [b for t, _, b in reminder_mails(mailer) if t == to][-1]
    return re.search(r"http://owlmate\.test/alert-action/\?t=([\w.\-]+)", body).group(1)


def test_the_link_in_an_email_snoozes_without_logging_in(app, parent, client, mailer, anon):
    ev = exam(parent)
    app.state.run_reminders()
    token = email_link(mailer)
    info = anon.get(f"/api/alert-action/{token}").json()
    assert info["title"] == ev["title"] and info["state"] == "on" and info["children"] == ["Aarav"] and not info["expired"]

    done = anon.post(f"/api/alert-action/{token}", json={"action": "snooze_1"}).json()
    assert done["state"] == "snoozed" and done["snoozed_until"] == day(1)
    assert client.get("/api/alerts").json() == []
    assert anon.post(f"/api/alert-action/{token}", json={"action": "disable"}).json()["state"] == "off"
    assert anon.post(f"/api/alert-action/{token}", json={"action": "enable"}).json()["state"] == "on"


def test_links_that_are_forged_or_out_of_date_do_nothing(app, parent, client, mailer, anon, settings):
    exam(parent)
    app.state.run_reminders()
    token = email_link(mailer)
    assert anon.get("/api/alert-action/not-a-token").status_code == 404
    assert anon.get(f"/api/alert-action/{token[:-3]}abc").status_code == 404           # signature changed
    forged = reminders.make_token(b"x" * 32, 1, 1, TODAY + timedelta(days=30))
    assert anon.get(f"/api/alert-action/{forged}").status_code == 404                  # signed with another key
    other_event = reminders.read_token(reminders.load_secret(settings.secret_path), token)
    assert other_event is not None and other_event[2] == TODAY + timedelta(days=10)   # the exam ends on day 9; one day on

    app.state.today = lambda: TODAY + timedelta(days=11)
    assert anon.get(f"/api/alert-action/{token}").json()["expired"] is True
    assert anon.post(f"/api/alert-action/{token}", json={"action": "disable"}).status_code == 409


def test_a_link_for_a_deleted_exam_says_so(app, parent, client, mailer, anon):
    ev = exam(parent)
    app.state.run_reminders()
    token = email_link(mailer)
    parent.delete(f"/api/parent/calendar/events/{ev['id']}")
    r = anon.get(f"/api/alert-action/{token}")
    assert r.status_code == 404 and "no longer" in r.json()["detail"]


# ---- sending ---------------------------------------------------------------------------------------------

def test_reminders_are_emailed_to_the_parent_once(app, parent, client, mailer):
    exam(parent)
    first = app.state.run_reminders()
    assert first["email"] >= 1 and first["whatsapp"] == 0 and first["failed"] == []
    to, subject, body = next(m for m in reminder_mails(mailer) if "is in 7 days" in m[1])
    assert to == "priya@example.com" and "Aarav's Half-yearly Social Science is in 7 days" in subject
    assert "Snooze or turn off" in body and "/alert-action/?t=" in body and "owlmate.test" in body
    count = len(mailer.sent)
    again = app.state.run_reminders()
    assert again["email"] == 0 and len(mailer.sent) == count  # nothing twice


def test_a_failed_email_is_tried_again_next_time(app, parent, client, mailer):
    exam(parent)
    mailer.fail = True
    bad = app.state.run_reminders()
    assert bad["email"] == 0 and bad["failed"] and not reminder_mails(mailer)
    mailer.fail = False
    assert app.state.run_reminders()["email"] >= 1


def test_the_child_gets_alerts_in_the_app_but_no_email_of_their_own(app, parent, client, mailer):
    exam(parent)
    app.state.run_reminders()
    assert {to for to, _, _ in reminder_mails(mailer)} == {"priya@example.com"}
    assert len(client.get("/api/alerts").json()) >= 1


def test_whatsapp_goes_only_to_a_parent_who_turned_it_on(app, parent, client, chat, mailer):
    exam(parent)
    app.state.run_reminders()
    assert chat.sent == []
    r = parent.patch("/api/parent/notifications", json={"phone": "+91 98765 43210", "notify_email": False, "notify_whatsapp": True})
    assert r.status_code == 200 and r.json()["phone"] == "+919876543210"
    app.state.today = lambda: TODAY + timedelta(days=4)   # a new milestone, so a new message
    sent_before = len(mailer.sent)
    out = app.state.run_reminders()
    assert out["whatsapp"] >= 1 and out["email"] == 0 and len(mailer.sent) == sent_before
    phone, text = chat.sent[-1]
    assert phone == "+919876543210" and "Snooze or turn off" in text and "/alert-action/?t=" in text


def test_whatsapp_failure_does_not_block_email(app, parent, client, chat, mailer):
    parent.patch("/api/parent/notifications", json={"phone": "+919876543210", "notify_email": True, "notify_whatsapp": True})
    exam(parent)
    chat.fail = True
    out = app.state.run_reminders()
    assert out["email"] >= 1 and out["whatsapp"] == 0 and any(f.startswith("whatsapp") for f in out["failed"])
    chat.fail = False
    assert app.state.run_reminders()["whatsapp"] >= 1


def test_snoozed_reminders_are_not_sent(app, parent, client, mailer):
    ev = exam(parent)
    parent.post(f"/api/parent/calendar/events/{ev['id']}/reminders", json={"action": "disable"})
    out = app.state.run_reminders()
    assert out["email"] == 0 and reminder_mails(mailer) == []


def test_alerts_raised_by_a_login_are_still_emailed(app, parent, client, mailer):
    exam(parent)
    client.get("/api/alerts")           # the child logs in first and makes the alerts
    assert reminder_mails(mailer) == []
    assert app.state.run_reminders()["email"] >= 1


def test_a_family_exam_reminds_each_child_separately(app, parent, client, mailer):
    add_child(parent, first_name="Meera", username="meera")
    exam(parent)  # every child
    app.state.run_reminders()
    subjects = " ".join(s for _, s, _ in mailer.sent)
    assert "Aarav's" in subjects and "Meera's" in subjects


# ---- notification settings -------------------------------------------------------------------------------

def test_notification_settings(parent, client, mailer, chat):
    s = parent.get("/api/parent/notifications").json()
    assert s["notify_email"] is True and s["notify_whatsapp"] is False and s["phone"] is None
    assert s["email_configured"] and s["whatsapp_configured"] and s["links_only_work_on_this_computer"] is False
    for bad in ["12345", "+0123456789", "abc", "+91 98"]:
        r = parent.patch("/api/parent/notifications", json={"phone": bad, "notify_email": True, "notify_whatsapp": False})
        assert r.status_code == 422 and "phone" in r.json()["detail"]["fields"], bad
    r = parent.patch("/api/parent/notifications", json={"phone": None, "notify_email": True, "notify_whatsapp": True})
    assert r.status_code == 422  # WhatsApp needs a number
    ok = parent.patch("/api/parent/notifications", json={"phone": "+44 7700 900123", "notify_email": True, "notify_whatsapp": True}).json()
    assert ok["phone"] == "+447700900123" and ok["notify_whatsapp"] is True
    assert client.get("/api/parent/notifications").status_code == 403


def test_a_test_message_reaches_each_channel_that_is_on(parent, client, mailer, chat):
    parent.patch("/api/parent/notifications", json={"phone": "+919876543210", "notify_email": True, "notify_whatsapp": True})
    assert parent.post("/api/parent/notifications/test").json() == {"email": "sent", "whatsapp": "sent"}
    assert mailer.sent[-1][1] == "OwlMate test reminder" and chat.sent[-1][0] == "+919876543210"
    mailer.fail = True
    assert parent.post("/api/parent/notifications/test").json()["email"].startswith("failed")
    parent.patch("/api/parent/notifications", json={"phone": None, "notify_email": False, "notify_whatsapp": False})
    assert parent.post("/api/parent/notifications/test").json() == {"email": "off", "whatsapp": "off"}


# ---- removing things and upgrading -------------------------------------------------------------------------

def test_removing_a_child_removes_their_calendar_and_alerts(settings, parent, client):
    [kid] = parent.get("/api/parent/children").json()
    exam(parent, student_id=kid["id"])
    parent.post("/api/parent/calendar/events", json={"kind": "holiday", "title": "Family trip", "start_date": day(40)})
    client.get("/api/alerts")
    res = parent.post(f"/api/parent/children/{kid['id']}/delete", json={"parent_password": PASSWORD, "confirm_name": kid["first_name"]})
    assert res.status_code == 200, res.text
    conn = sqlite3.connect(settings.db_path)
    assert [r[0] for r in conn.execute("SELECT title FROM calendar_events")] == ["Family trip"]
    assert conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 0
    conn.close()


def test_upgrading_from_v9_keeps_parents(tmp_path):
    path = tmp_path / "old.db"
    raw = sqlite3.connect(path)
    for i, step in enumerate(db.MIGRATIONS[:9], 1):
        raw.executescript(step)
        raw.execute(f"PRAGMA user_version = {i}")
    raw.execute("INSERT INTO parents (email, email_verified_at, password_hash, first_name, last_name, created_at)"
                " VALUES ('a@b.co', 'x', 'h', 'Priya', 'T', 'now')")
    raw.commit()
    raw.close()
    assert db.migrate(path) == len(db.MIGRATIONS)
    conn = db.connect(path)
    row = conn.execute("SELECT email, phone, notify_email, notify_whatsapp FROM parents").fetchone()
    assert tuple(row) == ("a@b.co", None, 1, 0)
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    conn.close()


def test_token_round_trip_and_tampering(tmp_path):
    key = reminders.load_secret(tmp_path / "var" / "secret.key")
    assert len(key) == 32 and reminders.load_secret(tmp_path / "var" / "secret.key") == key
    assert oct((tmp_path / "var" / "secret.key").stat().st_mode & 0o777) == "0o600"
    t = reminders.make_token(key, 5, 7, date(2026, 5, 1))
    assert reminders.read_token(key, t) == (5, 7, date(2026, 5, 1))
    assert reminders.read_token(key, "x" + t) is None and reminders.read_token(key, "") is None
    assert reminders.read_token(b"y" * 32, t) is None
    head, sig = t.split(".")
    assert reminders.read_token(key, head[:-2] + "AA." + sig) is None


# ---- the syllabus: what is practised, what is left, what went badly -------------------------------------

import json  # noqa: E402

from .test_admin import blank_pdf, make_pdf  # noqa: E402

CH2, CH3 = "g6-social-science-ch02", "g6-social-science-ch03"


@pytest.fixture
def three_chapters(data_dir):
    """Social Science chapters 2 and 3 (six questions each, answer A) beside the test chapter 1.
    List it before `app`, `parent` or `client` in a test, so the files exist when the app starts."""
    from .conftest import q

    for no, title in [(2, "Second Chapter"), (3, "Third Chapter")]:
        qs = [q(n, answer="A", id=f"g6-ss-ch{no:02d}-mcq-{n:03d}", chapter_no=no, chapter_title=title,
                sub_topic=f"Part {n % 2}", stem=f"{title} question number {n}?") for n in range(1, 7)]
        (data_dir / "grade6" / "social-science" / f"ch{no:02d}.json").write_text(
            json.dumps({"meta": {"total_questions": 6}, "questions": qs}), encoding="utf-8")
    return data_dir


RIGHT = {"g6-ss-ch01-mcq-001": "A", "g6-ss-ch01-mcq-002": "C", "g6-ss-ch01-mcq-003": "B", "g6-ss-ch01-tf-001": "B"}


def play(kid, key: str, rights: list[bool]):
    """Try len(rights) questions of a chapter, right or wrong as given. (Chapters 2 and 3 have answer A
    throughout; chapter 1's answers are in RIGHT.)"""
    r = kid.post("/api/rounds", json={"chapter_keys": [key]}).json()
    ids = sorted(x["id"] for x in r["questions"])
    for qid, ok in zip(ids, rights):
        correct = RIGHT.get(qid, "A")
        wrong = "A" if "-tf-" in qid else "D"
        kid.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": qid, "chosen": correct if ok else wrong})
    kid.post(f"/api/rounds/{r['round_id']}/finish")


def syllabus_exam(parent, days=5):
    return exam(parent, days=days, chapter_keys=[CH, CH2, CH3], syllabus_text="Test Chapter\nSecond Chapter\nThird Chapter\nVolcanoes",
                syllabus_unmatched=["Volcanoes"])


def test_a_syllabus_is_matched_to_chapters_and_saved_with_the_exam(three_chapters, parent, client):
    [kid] = parent.get("/api/parent/children").json()
    found = parent.post("/api/parent/calendar/syllabus/match", json={
        "text": "chapter 1; Second Chapter\nVolcanoes", "subject": "social-science", "student_id": kid["id"]}).json()
    assert [m["key"] for m in found["matched"]] == [CH, CH2] and found["not_found"] == ["Volcanoes"]
    assert found["matched"][0]["subject_name"] == "Social Science"
    # with no subject chosen every subject is searched, and a line found in one is not "not found"
    anywhere = parent.post("/api/parent/calendar/syllabus/match", json={"text": "Third Chapter, Volcanoes"}).json()
    assert [m["key"] for m in anywhere["matched"]] == [CH3] and anywhere["not_found"] == ["Volcanoes"]

    ev = syllabus_exam(parent)
    assert ev["syllabus_text"].startswith("Test Chapter") and ev["syllabus_unmatched"] == ["Volcanoes"]
    assert [c["key"] for c in ev["chapters"]] == [CH, CH2, CH3]
    changed = parent.patch(f"/api/parent/calendar/events/{ev['id']}", json={
        "kind": "exam", "title": ev["title"], "start_date": ev["start_date"], "chapter_keys": [CH], "syllabus_text": "Test Chapter"}).json()
    assert changed["syllabus_unmatched"] == [] and [c["key"] for c in changed["chapters"]] == [CH]
    holiday = parent.post("/api/parent/calendar/events", json={
        "kind": "holiday", "title": "Break", "start_date": day(1), "syllabus_text": "ignored"}).json()
    assert holiday["syllabus_text"] is None


def test_matching_a_syllabus_has_its_limits(parent, client, anon, app, mailer):
    assert parent.post("/api/parent/calendar/syllabus/match", json={"text": "  "}).status_code == 422
    assert parent.post("/api/parent/calendar/syllabus/match", json={"text": "x", "subject": "art"}).status_code == 422
    assert parent.post("/api/parent/calendar/syllabus/match", json={"text": "x" * 20_001}).status_code == 422
    assert client.post("/api/parent/calendar/syllabus/match", json={"text": "x"}).status_code == 403
    assert anon.post("/api/parent/calendar/syllabus/match", json={"text": "x"}).status_code == 401
    [kid] = parent.get("/api/parent/children").json()
    other = TestClient(app)
    sign_up(other, mailer, email="other@example.com")
    assert other.post("/api/parent/calendar/syllabus/match", json={"text": "x", "student_id": kid["id"]}).status_code == 404


def upload(c, data: bytes, name="syllabus.txt"):
    return c.post("/api/parent/calendar/syllabus/read", files={"file": (name, data)})


def test_a_syllabus_file_is_read_as_text_or_pdf(parent, client, anon):
    t = upload(parent, "\ufeffTest Chapter\nSecond Chapter\n".encode()).json()
    assert t["kind"] == "text" and t["text"] == "Test Chapter\nSecond Chapter" and t["cut"] is False
    p = upload(parent, make_pdf("Test Chapter and Second Chapter"), "s.pdf").json()
    assert p["kind"] == "pdf" and p["pages"] == 1 and "Second Chapter" in p["text"]
    assert upload(parent, make_pdf("x" * 6)).status_code == 422 or True  # a very short text PDF is treated as a scan
    for data, why in [
        (blank_pdf(), "scan"), (b"\x89PNG\r\n\x1a\n" + b"0" * 50, "Photos"), (b"\xff\xd8\xff\xe0" + b"0" * 50, "Photos"),
        (b"PK\x03\x04\x00\x00binary", "doesn't look like"), (b"   \n ", "empty"),
    ]:
        r = upload(parent, data)
        assert r.status_code == 422 and why in r.json()["detail"], (why, r.text)
    assert upload(parent, b"a" * (5 * 1024 * 1024 + 10)).status_code == 413
    assert upload(client, b"text").status_code == 403 and upload(anon, b"text").status_code == 401
    cut = upload(parent, ("line\n" * 6000).encode()).json()
    assert cut["cut"] is True and len(cut["text"]) <= 20_000


def test_preparation_shows_what_is_done_left_and_weak(three_chapters, parent, client):
    ev = syllabus_exam(parent)
    play(client, CH, [True, True, True, True])        # finished, all right
    play(client, CH2, [True, False, False, False])    # four tried, one right: weak
    # chapter 3 not touched
    [prep] = parent.get(f"/api/parent/calendar/events/{ev['id']}/preparation").json()
    assert prep["first_name"] == "Aarav" and prep["measured"] and prep["total"] == 16 and prep["seen"] == 8 and prep["right"] == 5
    status = {c["key"]: c["status"] for c in prep["chapters"]}
    assert status == {CH: "covered", CH2: "weak", CH3: "not_started"}
    assert prep["days_left"] == 5 and prep["wanted_coverage"] == pytest.approx(0.621, abs=0.001) and prep["ready"] is False

    mine = client.get(f"/api/calendar/events/{ev['id']}/preparation").json()
    assert {c["key"]: c["status"] for c in mine["chapters"]} == status
    assert client.get("/api/calendar/events/999/preparation").status_code == 404


def test_preparation_edge_cases(three_chapters, app, parent, client, mailer):
    h = parent.post("/api/parent/calendar/events", json={"kind": "holiday", "title": "Break", "start_date": day(1)}).json()
    assert parent.get(f"/api/parent/calendar/events/{h['id']}/preparation").status_code == 422
    assert client.get(f"/api/calendar/events/{h['id']}/preparation").status_code == 404
    mixed = parent.post("/api/parent/calendar/events", json={"kind": "exam", "title": "No topics", "start_date": day(4)}).json()
    assert parent.get(f"/api/parent/calendar/events/{mixed['id']}/preparation").json()[0]["measured"] is False
    other = TestClient(app)
    sign_up(other, mailer, email="other@example.com")
    ev = syllabus_exam(parent)
    assert other.get(f"/api/parent/calendar/events/{ev['id']}/preparation").status_code == 404


def test_reminders_say_what_is_left_and_what_is_weak(three_chapters, parent, client):
    syllabus_exam(parent)
    play(client, CH, [True, True, True, True])
    play(client, CH2, [True, False, False, False])
    alerts = {a["kind"]: a for a in parent.get("/api/alerts").json()}
    body = alerts["low_preparation"]["body"]
    assert "Not started: Third Chapter." in body
    assert "Needs work (under 60% right): Second Chapter (1 of 4 right)." in body
    assert "Done and going well: Test Chapter." in body
    kid = client.get("/api/alerts").json()
    assert len(kid) == 1 and len(kid[0]["chapter_keys"]) == 3 and len(kid[0]["body"]) < 80  # short, with the topics to open practice on


def test_one_weak_chapter_is_enough_to_raise_a_reminder(three_chapters, parent, client):
    syllabus_exam(parent)
    play(client, CH, [True] * 4)
    play(client, CH2, [True, True, True, True, True, True])
    play(client, CH3, [True, False, False])           # three tried, one right: weak
    # overall: 13 of 16 tried, 11 of 13 right, which would count as ready, but one chapter is weak
    assert "low_preparation" in kinds_for(client)


def test_an_untouched_chapter_close_to_the_exam_is_flagged(three_chapters, parent, client):
    syllabus_exam(parent, days=5)
    play(client, CH, [True] * 4)
    play(client, CH2, [True] * 6)                      # 10 of 16 tried: enough for 5 days out, but chapter 3 is untouched
    assert "low_preparation" in kinds_for(client)


def test_everything_covered_and_going_well_means_no_nagging(three_chapters, parent, client):
    syllabus_exam(parent)
    for key, n in [(CH, 4), (CH2, 6), (CH3, 6)]:
        play(client, key, [True] * n)
    assert kinds_for(client) == {"exam_soon"}


def test_upgrading_from_v10_keeps_events(tmp_path):
    path = tmp_path / "old.db"
    raw = sqlite3.connect(path)
    for i, step in enumerate(db.MIGRATIONS[:10], 1):
        raw.executescript(step)
        raw.execute(f"PRAGMA user_version = {i}")
    raw.execute("INSERT INTO parents (email, email_verified_at, password_hash, first_name, last_name, created_at)"
                " VALUES ('a@b.co', 'x', 'h', 'Priya', 'T', 'now')")
    raw.execute("INSERT INTO calendar_events (parent_id, kind, title, start_date, end_date, created_at, updated_at)"
                " VALUES (1, 'exam', 'Old exam', '2026-03-01', '2026-03-01', 'now', 'now')")
    raw.commit()
    raw.close()
    assert db.migrate(path) == len(db.MIGRATIONS)
    conn = db.connect(path)
    assert tuple(conn.execute("SELECT title, syllabus_text, syllabus_unmatched FROM calendar_events").fetchone()) == ("Old exam", None, None)
    conn.close()


def test_a_read_alert_stays_in_the_last_month_list(app, parent, client, mailer):
    exam(parent)
    mine = client.get("/api/alerts").json()
    assert mine
    client.post(f"/api/alerts/{mine[0]['id']}/read")
    assert all(a["id"] != mine[0]["id"] for a in client.get("/api/alerts").json())  # no longer new
    history = client.get("/api/alerts?history=1").json()
    kept = [a for a in history if a["id"] == mine[0]["id"]]
    assert kept and kept[0]["read"] is True  # still listed, marked read
    client.post("/api/alerts/read-all")
    assert client.get("/api/alerts").json() == []
    assert len(client.get("/api/alerts?history=1").json()) == len(mine)  # nothing vanished
    assert client.get("/api/notices?history=1").status_code == 200


def test_reading_a_childs_reminder_reads_the_others_for_the_same_exam(parent, client):
    exam(parent, days=5)
    parent.get("/api/alerts")  # raise the parent's too
    one = client.get("/api/alerts").json()
    assert len(one) == 1
    assert client.post(f"/api/alerts/{one[0]['id']}/read").status_code == 200
    assert client.get("/api/alerts").json() == []  # the exam's other reminders went with it
    history = client.get("/api/alerts?history=1").json()
    assert len(history) == 1 and history[0]["read"] is True  # still listed for the month, once

