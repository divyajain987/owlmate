"""Practising by board and by kind of question (objective, short answer, long answer), written answers that
the student marks themself, and papers read automatically into the shared question bank."""

import json
import shutil
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from owlmate_local import consent
from owlmate_local.app import create_app
from owlmate_local.config import AiSettings

from .conftest import CHILD_PASSWORD, FakeAi, SCHEMA, add_child, make_admin
from .test_knowledge import PAPER, add_paper, candidates
from .test_papers import approve, ask

CH = "g6-social-science-ch01"


def make_q(code, type_, seq, difficulty="easy", **extra):
    base = {
        "id": f"g6-ss-ch01-{code}-{seq:03d}", "grade": 6, "subject": "social-science", "chapter_no": 1,
        "chapter_title": "Rivers", "sub_topic": "Rivers", "type": type_, "difficulty": difficulty,
        "bloom_level": "remember", "stem": f"Question {code} {seq}?", "explanation": "Because it is so.", "marks": 1,
    }
    if type_ == "mcq":
        base.update(options=[{"key": k, "text": f"Option {k}"} for k in "ABCD"], correct_answer="A")
    else:
        base["correct_answer"] = f"The model answer for {code} {seq}."
    base.update(extra)
    return base


@pytest.fixture
def data_dir(tmp_path):
    d = tmp_path / "data"
    (d / "grade6" / "social-science").mkdir(parents=True)
    (d / "schemas").mkdir()
    shutil.copy(SCHEMA, d / "schemas" / "question.schema.json")
    qs = [
        make_q("mcq", "mcq", 1),                                   # no board: CBSE
        make_q("mcq", "mcq", 2, difficulty="hard", board="ICSE"),  # an ICSE question
        make_q("short", "short", 1, marks=2, marking_rubric=[{"point": "Names the river", "marks": 1}, {"point": "Says where it flows", "marks": 1}]),
        make_q("fill", "fill_blank", 1),
        make_q("short", "short", 2, marks=3),  # a short question worth 3 marks counts as a long answer
        make_q("long", "long", 1, difficulty="hard", marks=5),
    ]
    (d / "grade6" / "social-science" / "ch01.json").write_text(json.dumps({"meta": {"total_questions": len(qs)}, "questions": qs}))
    return d


def start(client, **body):
    return client.post("/api/rounds", json={"chapter_keys": [CH], **body})


def kinds(round_):
    return sorted(q["type"] for q in round_["questions"])


def test_the_chapter_list_counts_each_kind_at_each_level(client):
    [ch] = client.get("/api/chapters").json()
    assert ch["practice_count"] == 5  # the ICSE question is for another board
    assert ch["counts"]["easy"] == {"objective": 1, "short": 2, "long": 1}  # the 3-mark short question is long
    assert ch["counts"]["hard"] == {"objective": 0, "short": 0, "long": 1}


def test_a_student_picks_the_kind_of_question(client):
    assert kinds(start(client, qtype="objective").json()) == ["mcq"]
    assert kinds(start(client, qtype="short").json()) == ["fill_blank", "short"]
    assert kinds(start(client, qtype="long").json()) == ["long", "short"]  # a short question worth 3 marks is long
    assert kinds(start(client).json()) == ["fill_blank", "long", "mcq", "short", "short"]  # all is the default
    assert kinds(start(client, qtype="all", difficulty="hard").json()) == ["long"]


def test_a_written_question_worth_three_marks_or_more_is_a_long_answer():
    from owlmate_local.qbank import question_group

    assert question_group({"type": "short", "marks": 2}) == "short"
    assert question_group({"type": "short", "marks": 2.5}) == "short"
    assert question_group({"type": "short", "marks": 3}) == "long"
    assert question_group({"type": "fill_blank", "marks": 4}) == "long"
    assert question_group({"type": "fill_blank", "marks": 1}) == "short"
    assert question_group({"type": "long", "marks": 1}) == "long"
    assert question_group({"type": "mcq", "marks": 5}) == "objective"  # only written questions move


def test_nothing_of_that_kind_says_so(client):
    r = start(client, qtype="objective", difficulty="hard")  # the only hard objective question is ICSE
    assert r.status_code == 409 and "no hard objective questions" in r.json()["detail"]


def test_only_questions_of_the_students_own_board_are_offered(app, parent, client):
    add_child(parent, username="isha", board="ICSE")
    isha = TestClient(app)
    assert isha.post("/api/session/child", json={"username": "isha", "password": CHILD_PASSWORD}).status_code == 200
    [ch] = isha.get("/api/chapters").json()
    assert ch["practice_count"] == 1
    assert kinds(start(isha).json()) == ["mcq"]
    assert start(isha, qtype="short").status_code == 409


def test_a_written_answer_is_marked_by_the_app_against_the_answer_key(client):
    r = start(client, qtype="short").json()
    q = next(x for x in r["questions"] if x["type"] == "short")
    assert q["options"] == [] and "correct_answer" not in q
    url = f"/api/rounds/{r['round_id']}"
    assert client.post(f"{url}/answers", json={"question_id": q["id"], "chosen": "A"}).status_code == 422

    got = client.post(f"{url}/written", json={"question_id": q["id"], "text": "The model answer for short 1."}).json()
    assert got["auto"] is True and got["awarded"] == 2 and got["is_correct"] is True and got["marks"] == 2
    assert got["model_answer"].startswith("The model answer") and got["confidence"] == "high"
    assert [p["point"] for p in got["marking_rubric"]] == ["Names the river", "Says where it flows"]
    # marked once: asking again, or marking by hand, is refused
    assert client.post(f"{url}/written", json={"question_id": q["id"], "text": "again"}).status_code == 409
    assert client.post(f"{url}/written/mark", json={"question_id": q["id"], "awarded": 1}).status_code == 409


def test_a_wrong_or_empty_answer_gets_no_marks_and_a_partly_right_one_some(client):
    r = start(client, qtype="short").json()
    url = f"/api/rounds/{r['round_id']}"
    short = next(x for x in r["questions"] if x["type"] == "short")
    fill = next(x for x in r["questions"] if x["type"] == "fill_blank")
    half = client.post(f"{url}/written", json={"question_id": short["id"], "text": "the model answer"}).json()
    assert half["auto"] and half["awarded"] == 1 and half["is_correct"] is True  # half the key words: half the marks
    none = client.post(f"{url}/written", json={"question_id": fill["id"], "text": ""}).json()
    assert none["awarded"] == 0 and none["is_correct"] is False  # "I don't know" is allowed


def test_a_question_the_app_cannot_mark_is_marked_by_the_student(client, monkeypatch):
    monkeypatch.setattr("owlmate_local.app.grade_written", lambda q, t: None)
    r = start(client, qtype="short").json()
    q = next(x for x in r["questions"] if x["type"] == "short")
    url = f"/api/rounds/{r['round_id']}"
    assert client.post(f"{url}/written/mark", json={"question_id": q["id"], "awarded": 1}).status_code == 409  # write first
    reveal = client.post(f"{url}/written", json={"question_id": q["id"], "text": "My own words."}).json()
    assert reveal["auto"] is False and reveal["marks"] == 2
    assert client.post(f"{url}/written", json={"question_id": q["id"], "text": "again"}).status_code == 200  # shown again, not overwritten
    assert client.post(f"{url}/written/mark", json={"question_id": q["id"], "awarded": 3}).status_code == 422  # over the marks
    done = client.post(f"{url}/written/mark", json={"question_id": q["id"], "awarded": 1.3}).json()
    assert done["awarded"] == 1.5 and done["is_correct"] is True  # halves; half the marks or more counts as right


def test_results_and_progress_include_written_answers(client):
    r = start(client, qtype="short").json()
    url = f"/api/rounds/{r['round_id']}"
    qs = {q["type"]: q for q in r["questions"]}
    marked = client.post(f"{url}/written", json={"question_id": qs["short"]["id"], "text": "The model answer for short 1."}).json()
    assert marked["rewards"]["points"] == 0  # no stars for one answer: stars come from test scores
    client.post(f"{url}/written", json={"question_id": qs["fill_blank"]["id"], "text": ""})  # "I don't know" is allowed
    res = client.post(f"{url}/finish").json()
    assert (res["total"], res["correct"], res["percent"]) == (2, 1, 50)
    short = next(i for i in res["items"] if i["type"] == "short")
    assert short["written"] == {"text": "The model answer for short 1.", "awarded": 2, "marks": 2}
    assert short["correct_answer"].startswith("The model answer") and len(short["marking_rubric"]) == 2
    assert client.get("/api/progress").json()["answers"] == 2
    retry = client.post("/api/rounds", json={"kind": "retry_wrong", "from_round_id": r["round_id"]}).json()
    assert [q["type"] for q in retry["questions"]] == ["fill_blank"]


def test_a_multiple_choice_question_is_not_a_written_one(client):
    r = start(client, qtype="objective").json()
    q = r["questions"][0]
    assert client.post(f"/api/rounds/{r['round_id']}/written", json={"question_id": q["id"], "text": "x"}).status_code == 422


def test_a_parent_sees_the_written_answer(parent, client):
    r = start(client, qtype="long", difficulty="hard").json()  # the long question, worth 5
    url = f"/api/rounds/{r['round_id']}"
    qid = r["questions"][0]["id"]
    client.post(f"{url}/written", json={"question_id": qid, "text": "A long answer."})
    client.post(f"{url}/finish")
    child_id = parent.get("/api/parent/children").json()[0]["id"]
    seen = parent.get(f"/api/parent/children/{child_id}/rounds/{r['round_id']}").json()
    assert seen["items"][0]["written"]["text"] == "A long answer." and seen["items"][0]["written"]["awarded"] is not None


# ---- papers read automatically into the shared bank --------------------------------------------------

@pytest.fixture
def auto(settings, mailer):
    """An app that reads new papers by itself, at once (the real wait is a minute), with its own fake AI."""
    fake = FakeAi()
    s = replace(settings, ai=AiSettings(api_key="not-a-real-key", auto_read=True, auto_read_delay=0))
    return create_app(s, mailer=mailer, ai=fake), fake, s


def test_an_owner_upload_is_read_without_the_button_and_waits_for_approval(auto):
    app, fake, s = auto
    make_admin(s)
    owner = TestClient(app)
    assert owner.post("/api/session/admin", json={"email": "owner@example.com", "password": "owner password 1"}).status_code == 200
    add_paper(owner)
    app.state.auto_sweep()
    app.state.wait_for_jobs()
    assert len(fake.calls) == 1
    assert [c["number"] for c in candidates(owner)] == ["1", "2", "3", "4", "5"]
    job = owner.get("/api/admin/kb/candidates").json()[0]["job"]
    assert job["board"] == "CBSE" and (job["grade"], job["subject"]) == (6, "social-science")
    app.state.auto_sweep()
    app.state.wait_for_jobs()
    assert len(fake.calls) == 1  # the same paper is never read twice


def test_a_paper_without_grade_and_subject_or_a_book_is_not_read_by_itself(auto):
    app, fake, s = auto
    make_admin(s)
    owner = TestClient(app)
    owner.post("/api/session/admin", json={"email": "owner@example.com", "password": "owner password 1"})
    owner.post("/api/admin/library/files", data={"kind": "question_paper", "title": "No grade"}, files={"file": ("a.txt", b"Some paper text. " * 5)})
    owner.post("/api/admin/library/files", data={"kind": "book", "title": "A book", "grade": "6", "subject": "maths"}, files={"file": ("b.txt", b"Some book text. " * 5)})
    assert app.state.auto_sweep() == 0 and fake.calls == []


def test_a_parents_paper_is_read_only_with_their_agreement(auto, mailer):
    app, fake, s = auto
    from .conftest import sign_up

    make_admin(s)
    owner = TestClient(app)
    owner.post("/api/session/admin", json={"email": "owner@example.com", "password": "owner password 1"})
    parent = TestClient(app)
    sign_up(parent, mailer)
    add_child(parent, board="ICSE")
    assert ask(parent).status_code in (200, 201) and approve(owner).status_code == 200
    up = parent.post("/api/parent/library/uploads", data={**PAPER, "title": "Mine"}, files={"file": ("p.txt", b"Parent's worksheet text. " * 5)})
    assert up.status_code == 201
    app.state.auto_sweep()
    app.state.wait_for_jobs()
    assert len(fake.calls) == 1
    assert owner.get("/api/admin/kb/candidates").json()[0]["job"]["board"] == "ICSE"  # the parent's child follows ICSE

    # a parent who withdrew gets nothing read
    from owlmate_local import db
    with db.session(s.db_path) as conn:
        conn.execute("UPDATE library_access SET status = 'revoked'")
    parent.post("/api/parent/library/uploads", data={**PAPER, "title": "Second"}, files={"file": ("q.txt", b"Another worksheet text. " * 5)})
    assert app.state.auto_sweep() == 0 and len(fake.calls) == 1


def test_an_approved_question_is_practised_by_every_student_of_that_board(auto, mailer):
    app, fake, s = auto
    from .conftest import sign_up

    make_admin(s)
    owner = TestClient(app)
    owner.post("/api/session/admin", json={"email": "owner@example.com", "password": "owner password 1"})
    add_paper(owner)
    app.state.auto_sweep()
    app.state.wait_for_jobs()
    job_id = owner.get("/api/admin/kb/candidates").json()[0]["job"]["id"]
    assert owner.post(f"/api/admin/kb/jobs/{job_id}/approve-ready").json()["approved"] == 2
    for name in ("one", "two"):  # two different families
        p = TestClient(app)
        sign_up(p, mailer, email=f"{name}@example.com")
        add_child(p, username=name)
        c = TestClient(app)
        c.post("/api/session/child", json={"username": name, "password": CHILD_PASSWORD})
        [ch] = c.get("/api/chapters").json()
        assert ch["practice_count"] == 5 + 2  # the five already there for a CBSE student, plus the two approved


def test_an_answer_written_on_paper_is_marked_by_the_student(client):
    r = start(client, qtype="short").json()
    q = next(x for x in r["questions"] if x["type"] == "short")
    url = f"/api/rounds/{r['round_id']}"
    got = client.post(f"{url}/written", json={"question_id": q["id"], "text": "", "on_paper": True}).json()
    assert got["auto"] is False and got["model_answer"].startswith("The model answer")  # shown so the child can compare
    done = client.post(f"{url}/written/mark", json={"question_id": q["id"], "awarded": 2}).json()
    assert done["awarded"] == 2 and done["is_correct"] is True
