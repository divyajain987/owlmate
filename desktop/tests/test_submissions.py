"""A child hands in handwritten answers, the answer key opens, a parent marks by hand and progress learns from the marks."""

import pytest
from fastapi.testclient import TestClient

from .conftest import sign_up
from .test_assignments import child_client, clock, due, paper  # noqa: F401  (fixtures)
from .test_paper_generator import data_dir, kid  # noqa: F401


def jpg(n=0):
    return b"\xff\xd8\xff\xe0" + f"page {n}".encode() * 8


@pytest.fixture
def test_id(parent, client, kid, paper):
    parent.post(f"/api/parent/papers/{paper['id']}/assign", json={"student_ids": [kid], "due_at": due(30)})
    return client.get("/api/tests").json()[0]["id"]


def hand_in(client, test_id, n=2):
    return client.post(f"/api/tests/{test_id}/submit", files=[("files", (f"p{i}.jpg", jpg(i))) for i in range(n)], data={"note": "Done"})


def everything_right(parent, test_id, fraction=1.0):
    m = parent.get(f"/api/parent/assignments/{test_id}/marking").json()
    return m, [{"question_id": q["id"], "awarded": round(q["marks"] * fraction * 2) / 2} for q in m["questions"]]


def test_the_answer_key_stays_locked_until_the_answers_are_handed_in(parent, client, test_id):
    assert client.get(f"/api/tests/{test_id}/answer-key").status_code == 403
    assert client.get(f"/api/tests/{test_id}/submission").json()["key_unlocked"] is False
    r = hand_in(client, test_id)
    assert r.status_code == 201 and r.json()["status"] == "submitted" and r.json()["answer_files"] == 2
    key = client.get(f"/api/tests/{test_id}/answer-key")
    assert key.status_code == 200 and key.content[:5] == b"%PDF-" and "answer-key" in key.headers["content-disposition"]
    t = client.get("/api/tests").json()[0]
    assert t["status"] == "done" and t["submission"] == "submitted"


def test_the_parent_is_told_and_sees_the_pages_and_the_key(parent, client, test_id):
    hand_in(client, test_id)
    n = [x for x in parent.get("/api/notices").json() if x["kind"] == "test_submitted"]
    assert n and "handed in answers" in n[0]["title"]
    m = parent.get(f"/api/parent/assignments/{test_id}/marking").json()
    assert m["submission"]["answer_files"] == 2 and len(m["files"]) == 2 and m["questions"][0]["answer"] != ""
    f = parent.get(f"/api/parent/submission-files/{m['files'][0]['id']}")
    assert f.status_code == 200 and f.content.startswith(b"\xff\xd8\xff")


def test_only_pictures_and_pdfs_and_not_too_many(client, test_id):
    assert client.post(f"/api/tests/{test_id}/submit", files=[("files", ("x.txt", b"hello"))]).status_code == 422
    assert client.post(f"/api/tests/{test_id}/submit", files=[("files", ("x.jpg", b""))]).status_code == 422
    assert hand_in(client, test_id, 13).status_code == 422


def test_marks_are_checked_and_a_draft_can_be_kept(parent, client, test_id):
    hand_in(client, test_id)
    m, marks = everything_right(parent, test_id)
    first = marks[0]
    assert parent.put(f"/api/parent/assignments/{test_id}/marks", json={"marks": [{"question_id": first["question_id"], "awarded": 999}]}).status_code == 422
    assert parent.put(f"/api/parent/assignments/{test_id}/marks", json={"marks": [{"question_id": first["question_id"], "awarded": 0.3}]}).status_code == 422
    assert parent.put(f"/api/parent/assignments/{test_id}/marks", json={"marks": [{"question_id": "nope", "awarded": 1}]}).status_code == 422
    draft = parent.put(f"/api/parent/assignments/{test_id}/marks", json={"marks": marks[:2]}).json()
    assert draft["submission"]["status"] == "submitted" and len(draft["marks"]) == 2
    short = parent.put(f"/api/parent/assignments/{test_id}/marks", json={"marks": marks[:2], "finish": True})
    assert short.status_code == 422 and "Missing" in short.json()["detail"]


def test_a_finished_marking_tells_the_child_and_feeds_progress(parent, client, test_id):
    hand_in(client, test_id)
    m, marks = everything_right(parent, test_id, 1.0)
    marks[0]["awarded"] = 0  # one wrong answer
    before = client.get("/api/progress").json()["answers"]
    r = parent.put(f"/api/parent/assignments/{test_id}/marks", json={"marks": marks, "finish": True})
    assert r.status_code == 200 and r.json()["submission"]["status"] == "marked" and r.json()["result"]["total_marks"] == m["total_marks"]
    bank_answers = len([q for q in m["questions"] if not q["id"].startswith(("own:", "lib"))])
    assert client.get("/api/progress").json()["answers"] > before and bank_answers > 0
    note = [x for x in client.get("/api/notices").json() if x["kind"] == "test_marked"]
    assert note and "You scored" in note[0]["body"]
    res = client.get(f"/api/tests/{test_id}/result").json()
    assert res["total_awarded"] == sum(q["awarded"] for q in res["questions"]) and res["percent"] < 100
    assert any(q["awarded"] == 0 for q in res["questions"])
    assert client.get("/api/tests").json()[0]["submission"] == "marked"


def test_a_re_mark_replaces_the_earlier_marks_without_double_counting(parent, client, test_id):
    hand_in(client, test_id)
    m, marks = everything_right(parent, test_id, 1.0)
    parent.put(f"/api/parent/assignments/{test_id}/marks", json={"marks": marks, "finish": True})
    first = client.get("/api/progress").json()["answers"]
    low = [{**x, "awarded": 0} for x in marks]
    parent.put(f"/api/parent/assignments/{test_id}/marks", json={"marks": low})  # no finish flag: still a re-mark
    assert client.get("/api/progress").json()["answers"] == first
    assert client.get(f"/api/tests/{test_id}/result").json()["total_awarded"] == 0
    assert client.post(f"/api/tests/{test_id}/submit", files=[("files", ("a.jpg", jpg()))]).status_code == 409


def test_a_parent_can_mark_without_pictures_and_add_the_pages_themselves(parent, client, test_id):
    m, marks = everything_right(parent, test_id, 0.5)
    r = parent.put(f"/api/parent/assignments/{test_id}/marks", json={"marks": marks, "finish": True})
    assert r.status_code == 200 and r.json()["submission"]["submitted_by"] == "parent"
    assert parent.post(f"/api/parent/assignments/{test_id}/answer-sheet", files=[("files", ("a.png", b"\x89PNG\r\n\x1a\n" + b"x" * 20))]).status_code == 201


def test_a_marked_sheet_is_kept_only_with_the_parents_tick(parent, client, test_id):
    hand_in(client, test_id)
    sheet = {"files": ("marked.jpg", jpg(5))}
    no = parent.post(f"/api/parent/assignments/{test_id}/marked-sheet", files=[("files", sheet["files"])], data={"learn_ok": "false"})
    assert no.status_code == 422
    ok = parent.post(f"/api/parent/assignments/{test_id}/marked-sheet", files=[("files", sheet["files"])], data={"learn_ok": "true"})
    assert ok.status_code == 201 and [f for f in ok.json()["files"] if f["kind"] == "marked" and f["learn_ok"]]


def test_nobody_else_can_reach_it(app, mailer, parent, client, test_id):
    hand_in(client, test_id)
    other = TestClient(app)
    sign_up(other, mailer, email="other@example.com")
    assert other.get(f"/api/parent/assignments/{test_id}/marking").status_code == 404
    assert other.put(f"/api/parent/assignments/{test_id}/marks", json={"marks": []}).status_code == 404
    m = parent.get(f"/api/parent/assignments/{test_id}/marking").json()
    assert other.get(f"/api/parent/submission-files/{m['files'][0]['id']}").status_code == 404
    assert child_client(app).get(f"/api/parent/assignments/{test_id}/marking").status_code in (401, 403)
