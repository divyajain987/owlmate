"""Assigning a practice test to children with a date and time, and what the child and the parent are told."""

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from .conftest import CHILD_PASSWORD, add_child, sign_up
from .test_paper_generator import body, data_dir, kid  # noqa: F401  (data_dir and kid are fixtures)

NOW = datetime(2026, 12, 20, 9, 0)


@pytest.fixture
def clock(app):
    app.state.now = lambda: NOW
    return app


def due(hours):
    return (NOW + timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M")


@pytest.fixture
def paper(clock, parent, kid):
    return parent.post("/api/parent/papers", json=body(kid)).json()


def child_client(app, username="aarav"):
    c = TestClient(app)
    assert c.post("/api/session/child", json={"username": username, "password": CHILD_PASSWORD}).status_code == 200
    return c


def test_a_parent_assigns_a_test_and_the_child_sees_it_and_is_alerted(app, clock, parent, client, kid, paper):
    r = parent.post(f"/api/parent/papers/{paper['id']}/assign", json={"student_ids": [kid], "due_at": due(30), "note": "Do it quietly"})
    assert r.status_code == 200, r.text
    [a] = r.json()["assignments"]
    assert a["child"] == "Aarav" and a["status"] == "assigned" and a["due_at"] == due(30) and a["due_label"].startswith("Mon 21 Dec, 3:00 PM")
    [t] = client.get("/api/tests").json()
    assert t["title"] == paper["title"] and t["total_marks"] == 23 and t["status"] == "assigned" and t["overdue"] is False and t["note"] == "Do it quietly"
    [n] = client.get("/api/notices").json()
    assert n["kind"] == "test_assigned" and "New practice test" in n["title"] and "Mon 21 Dec, 3:00 PM" in n["body"] and "Do it quietly" in n["body"]
    assert n["assignment_id"] == t["id"]


def test_it_can_go_to_several_children_and_a_child_only_sees_their_own(app, clock, parent, client, kid, paper):
    add_child(parent, username="isha", first_name="Isha")
    ids = {c["first_name"]: c["id"] for c in parent.get("/api/parent/children").json()}
    r = parent.post(f"/api/parent/papers/{paper['id']}/assign", json={"student_ids": list(ids.values()), "due_at": due(24)}).json()
    assert sorted(a["child"] for a in r["assignments"]) == ["Aarav", "Isha"]
    isha = child_client(app, "isha")
    assert len(client.get("/api/tests").json()) == 1 and len(isha.get("/api/tests").json()) == 1
    mine = client.get("/api/tests").json()[0]["id"]
    assert isha.get(f"/api/tests/{mine}/pdf").status_code == 404 and isha.post(f"/api/tests/{mine}/done").status_code == 404


def test_the_time_must_be_in_the_future_and_the_child_must_be_yours(app, clock, mailer, parent, kid, paper):
    url = f"/api/parent/papers/{paper['id']}/assign"
    assert parent.post(url, json={"student_ids": [kid], "due_at": due(-2)}).status_code == 422
    assert parent.post(url, json={"student_ids": [kid], "due_at": "tomorrow"}).status_code == 422
    assert parent.post(url, json={"student_ids": [], "due_at": due(5)}).status_code == 422
    other = TestClient(app)
    sign_up(other, mailer, email="other@example.com")
    assert other.post(url, json={"student_ids": [kid], "due_at": due(5)}).status_code == 404  # not their paper
    assert parent.post(url, json={"student_ids": [kid + 99], "due_at": due(5)}).status_code == 404  # not their child


def test_the_child_downloads_the_test_without_the_answer_key_and_marks_it_done(app, clock, parent, client, kid, paper):
    parent.post(f"/api/parent/papers/{paper['id']}/assign", json={"student_ids": [kid], "due_at": due(30)})
    t = client.get("/api/tests").json()[0]
    pdf = client.get(f"/api/tests/{t['id']}/pdf")
    assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-" and "with-answers" not in pdf.headers["content-disposition"]
    from io import BytesIO

    from pypdf import PdfReader

    text = "\n".join(p.extract_text() for p in PdfReader(BytesIO(pdf.content)).pages)
    assert "Answer key" not in text
    done = client.post(f"/api/tests/{t['id']}/done").json()
    assert done["status"] == "done" and done["done_at"]
    assert client.post(f"/api/tests/{t['id']}/done").status_code == 409
    assert client.get("/api/notices").json() == []  # the alert goes away once it is done
    [pn] = parent.get("/api/notices").json()
    assert pn["kind"] == "test_done" and "Aarav finished a practice test" in pn["title"]


def test_due_soon_and_overdue_alerts_come_once_each(app, clock, parent, client, kid, paper, mailer):
    parent.post(f"/api/parent/papers/{paper['id']}/assign", json={"student_ids": [kid], "due_at": due(30)})
    [first] = client.get("/api/notices").json()
    client.post(f"/api/notices/{first['id']}/read")
    assert client.get("/api/notices").json() == []  # more than a day to go: nothing new yet

    app.state.now = lambda: NOW + timedelta(hours=10)  # 20 hours left
    [soon] = client.get("/api/notices").json()
    assert soon["kind"] == "test_due_soon" and "Due soon" in soon["title"]
    client.post(f"/api/notices/{soon['id']}/read")
    assert client.get("/api/notices").json() == []  # not raised twice

    app.state.now = lambda: NOW + timedelta(hours=31)  # an hour late
    mailer.sent.clear()
    [late] = client.get("/api/notices").json()
    assert late["kind"] == "test_overdue" and "Overdue" in late["title"]
    assert [t["overdue"] for t in client.get("/api/tests").json()] == [True]
    [pn] = [n for n in parent.get("/api/notices").json() if n["kind"] == "test_overdue"]
    assert "overdue" in pn["title"] and any("overdue" in m[1] for m in mailer.sent)  # the parent is told, in the bell and by email
    client.get("/api/notices")
    assert len([n for n in parent.get("/api/notices").json() if n["kind"] == "test_overdue"]) == 1


def test_a_finished_test_raises_no_overdue_alert(app, clock, parent, client, kid, paper):
    parent.post(f"/api/parent/papers/{paper['id']}/assign", json={"student_ids": [kid], "due_at": due(5)})
    client.post(f"/api/tests/{client.get('/api/tests').json()[0]['id']}/done")
    app.state.now = lambda: NOW + timedelta(days=3)
    assert client.get("/api/notices").json() == []


def test_reassigning_changes_the_time_and_alerts_again(app, clock, parent, client, kid, paper):
    url = f"/api/parent/papers/{paper['id']}/assign"
    parent.post(url, json={"student_ids": [kid], "due_at": due(30)})
    parent.post(url, json={"student_ids": [kid], "due_at": due(60)})
    [t] = client.get("/api/tests").json()
    assert t["due_at"] == due(60)
    [n] = client.get("/api/notices").json()  # one alert, for the new time, not two
    assert "Tue 22 Dec" in n["body"]


def test_the_parent_sees_the_status_and_can_cancel(app, clock, parent, client, kid, paper):
    parent.post(f"/api/parent/papers/{paper['id']}/assign", json={"student_ids": [kid], "due_at": due(30)})
    [a] = parent.get(f"/api/parent/papers/{paper['id']}/assignments").json()
    assert a["status"] == "assigned" and parent.get("/api/parent/assignments").json()[0]["id"] == a["id"]
    assert parent.delete(f"/api/parent/papers/{paper['id']}/assignments/{kid}").status_code == 204
    assert parent.get(f"/api/parent/papers/{paper['id']}/assignments").json() == []
    assert client.get("/api/tests").json() == [] and client.get("/api/notices").json() == []
    assert parent.delete(f"/api/parent/papers/{paper['id']}/assignments/{kid}").status_code == 204  # cancelling again is harmless


def test_assigning_to_a_child_of_another_grade_warns(app, clock, parent, kid, paper):
    add_child(parent, username="meera", first_name="Meera", grade="7")
    ids = {c["first_name"]: c["id"] for c in parent.get("/api/parent/children").json()}
    r = parent.post(f"/api/parent/papers/{paper['id']}/assign", json={"student_ids": [ids["Meera"]], "due_at": due(30)}).json()
    assert any("Meera is in Grade 7" in w for w in r["warnings"])


def test_deleting_the_test_removes_the_assignment(app, clock, parent, client, kid, paper):
    parent.post(f"/api/parent/papers/{paper['id']}/assign", json={"student_ids": [kid], "due_at": due(30)})
    assert parent.delete(f"/api/parent/papers/{paper['id']}").status_code == 204
    assert client.get("/api/tests").json() == [] and client.get("/api/notices").json() == []


def test_only_parents_assign_and_only_children_list_tests(app, clock, parent, client, kid, paper, anon):
    assert client.post(f"/api/parent/papers/{paper['id']}/assign", json={"student_ids": [kid], "due_at": due(30)}).status_code == 403
    assert parent.get("/api/tests").status_code == 403 and anon.get("/api/tests").status_code == 401
