"""Practice over several topics, difficulty, random order, question marks and reports, topic lists,
and progress by subject."""

import json
import sqlite3

import pytest

from owlmate_local import db

from .conftest import q

SS1 = "g6-social-science-ch01"
SS2 = "g6-social-science-ch02"
MA1 = "g6-maths-ch01"


def make(seq, subject, code, chapter_no, title, difficulty="easy", sub_topic="Topic One", answer="A", **extra):
    return q(
        seq, difficulty=difficulty, answer=answer, sub_topic=sub_topic, subject=subject, chapter_no=chapter_no,
        chapter_title=title, id=f"g6-{code}-ch{chapter_no:02d}-mcq-{seq:03d}", stem=f"{title} question number {seq}?",
        **extra,
    )


@pytest.fixture
def rich(data_dir):
    """Two social science chapters and one maths chapter, with all three difficulties."""
    ss2 = [make(n, "social-science", "ss", 2, "Second Chapter", d, sub_topic=t)
           for n, d, t in [(1, "easy", "Rivers"), (2, "easy", "Rivers"), (3, "medium", "Hills"),
                           (4, "medium", "Hills"), (5, "hard", "Hills"), (6, "hard", "Rivers")]]
    maths = [make(n, "maths", "ma", 1, "Fractions", d, sub_topic="Halves")
             for n, d in [(1, "easy"), (2, "medium"), (3, "hard")]]
    for sub, ch, qs in [("social-science", 2, ss2), ("maths", 1, maths)]:
        folder = data_dir / "grade6" / sub
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"ch{ch:02d}.json").write_text(
            json.dumps({"meta": {"total_questions": len(qs)}, "questions": qs}), encoding="utf-8")
    return data_dir


def start(client, **body):
    return client.post("/api/rounds", json=body)


def finish_all(client, r, answer="A"):
    for item in r["questions"]:
        client.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": item["id"], "chosen": answer})
    return client.post(f"/api/rounds/{r['round_id']}/finish").json()


# ---- rounds over several topics -------------------------------------------------------------

def test_a_round_can_cover_several_chapters(rich, client):
    res = start(client, chapter_keys=[SS1, SS2])
    assert res.status_code == 201
    r = res.json()
    assert r["kind"] == "custom" and len(r["questions"]) == 4 + 6
    assert r["chapter"]["key"] == "custom" and "Test Chapter" in r["chapter"]["title"]
    done = finish_all(client, r)
    assert done["chapter"]["title"] == r["chapter"]["title"] and done["total"] == 10


def test_a_single_whole_chapter_is_still_a_chapter_round(rich, client):
    assert start(client, chapter_keys=[SS2]).json()["kind"] == "chapter"
    assert start(client, chapter_key=SS2).json()["kind"] == "chapter"  # the older form
    assert start(client, chapter_keys=[SS2], difficulty="hard").json()["kind"] == "custom"
    assert start(client, chapter_keys=[SS2], count=3).json()["kind"] == "custom"


def test_difficulty_picks_only_that_level_in_book_order(rich, client):
    r = start(client, chapter_keys=[SS2], difficulty="medium").json()
    assert [x["difficulty"] for x in r["questions"]] == ["medium", "medium"]
    ids = [x["id"] for x in r["questions"]]
    assert ids == sorted(ids)
    both = start(client, chapter_keys=[SS1, SS2], difficulty="hard").json()
    assert [x["id"] for x in both["questions"]] == ["g6-ss-ch02-mcq-005", "g6-ss-ch02-mcq-006"]


def test_any_difficulty_shows_questions_in_random_order(rich, client):
    orders = {tuple(x["id"] for x in start(client, chapter_keys=[SS2]).json()["questions"]) for _ in range(12)}
    assert len(orders) > 1
    assert all(sorted(o) == sorted(next(iter(orders))) for o in orders)  # always the same six questions


def test_count_takes_a_random_sample_without_repeats(rich, client):
    r = start(client, chapter_keys=[SS1, SS2], count=4).json()
    ids = [x["id"] for x in r["questions"]]
    assert len(ids) == 4 and len(set(ids)) == 4
    seen = {tuple(sorted(x["id"] for x in start(client, chapter_keys=[SS2], count=3).json()["questions"]))
            for _ in range(15)}
    assert len(seen) > 1  # not always the same three
    hard = start(client, chapter_keys=[SS2], difficulty="easy", count=1).json()
    assert len(hard["questions"]) == 1
    everything = start(client, chapter_keys=[SS2], count=50).json()
    assert len(everything["questions"]) == 6 and everything["kind"] == "chapter"


def test_bad_topic_choices_are_refused(rich, client):
    assert start(client).status_code == 422
    assert start(client, chapter_keys=[]).status_code == 422
    assert start(client, chapter_keys=["nope"]).status_code == 404
    assert start(client, chapter_keys=[SS1, MA1]).status_code == 422  # one subject at a time
    r = start(client, chapter_keys=[SS1], difficulty="hard")
    assert r.status_code == 409 and "hard" in r.json()["detail"]
    assert start(client, chapter_keys=[SS1], difficulty="tough").status_code == 422


def test_chapters_list_says_how_many_of_each_level(rich, client):
    by_key = {c["key"]: c for c in client.get("/api/chapters").json()}
    assert by_key[SS2]["by_difficulty"] == {"easy": 2, "medium": 2, "hard": 2}
    assert by_key[SS1]["by_difficulty"] == {"easy": 4, "medium": 0, "hard": 0}


def test_retrying_a_multi_topic_round_keeps_its_label(rich, client):
    r = start(client, chapter_keys=[SS1, SS2], count=5).json()
    done = finish_all(client, r, "B")
    retry = start(client, kind="retry_wrong", from_round_id=r["round_id"]).json()
    assert retry["chapter"]["title"] == done["chapter"]["title"] and retry["kind"] == "retry_wrong"


# ---- marking questions ---------------------------------------------------------------------

QID = "g6-ss-ch01-mcq-001"


def test_marks_can_be_set_and_cleared(rich, client):
    assert client.put(f"/api/questions/{QID}/marks/favourite").json() == {"marks": ["favourite"]}
    assert client.put(f"/api/questions/{QID}/marks/revisit").json()["marks"] == ["favourite", "revisit"]
    assert client.put(f"/api/questions/{QID}/marks/revisit").json()["marks"] == ["favourite", "revisit"]  # again: no change
    assert client.delete(f"/api/questions/{QID}/marks/favourite").json() == {"marks": ["revisit"]}
    r = start(client, chapter_keys=[SS1]).json()
    items = client.get(f"/api/rounds/{r['round_id']}").json()["items"]
    assert all(i["marks"] == 1 for i in items)  # "marks" stays the points a question is worth
    mine = {i["id"]: i["my_marks"] for i in items}
    assert mine[QID] == ["revisit"] and mine["g6-ss-ch01-mcq-002"] == []


def test_every_mark_in_the_set_works_and_others_do_not(rich, client):
    for mark in ["important", "revisit", "favourite", "dont_know", "out_of_syllabus"]:
        assert client.put(f"/api/questions/{QID}/marks/{mark}").status_code == 200
    assert client.put(f"/api/questions/{QID}/marks/lovely").status_code == 404
    assert client.put(f"/api/questions/{QID}/marks/incorrect").status_code == 422  # needs a report
    assert client.put("/api/questions/g6-ss-ch99-mcq-001/marks/revisit").status_code == 404


def test_a_draft_question_cannot_be_marked(rich, client):
    assert client.put("/api/questions/g6-ss-ch05-mcq-001/marks/revisit").status_code == 404


def test_reporting_a_mistake_needs_words_and_sets_the_mark(rich, client, admin):
    assert client.post(f"/api/questions/{QID}/report", json={"text": "no"}).status_code == 422
    r = client.post(f"/api/questions/{QID}/report", json={"text": "The answer should be B because the book says so."})
    assert r.status_code == 201 and r.json()["marks"] == ["incorrect"]
    [rep] = admin.get("/api/admin/reports").json()
    assert rep["kind"] == "incorrect" and "book says so" in rep["text"]
    assert rep["question"]["id"] == QID and rep["question"]["correct_answer"] == "A"
    assert rep["reporter"] == {"first_name": "Aarav", "grade": 6} and rep["changed_since"] is False
    # clearing the mark leaves the report for the owner to read
    assert client.delete(f"/api/questions/{QID}/marks/incorrect").json()["marks"] == []
    assert len(admin.get("/api/admin/reports").json()) == 1


def test_a_student_cannot_flood_one_question_with_reports(rich, client):
    for n in range(3):
        assert client.post(f"/api/questions/{QID}/report", json={"text": f"Something is wrong, take {n}"}).status_code == 201
    assert client.post(f"/api/questions/{QID}/report", json={"text": "Still wrong, I think"}).status_code == 409


def test_out_of_syllabus_tells_the_owner_and_can_be_taken_back(rich, client, admin):
    client.put(f"/api/questions/{QID}/marks/out_of_syllabus")
    client.put(f"/api/questions/{QID}/marks/out_of_syllabus")  # twice: still one note
    [rep] = admin.get("/api/admin/reports").json()
    assert rep["kind"] == "out_of_syllabus" and rep["text"] == ""
    client.delete(f"/api/questions/{QID}/marks/out_of_syllabus")
    assert admin.get("/api/admin/reports").json() == []


def test_owner_can_decide_reports_and_sees_the_count(rich, client, admin):
    client.post(f"/api/questions/{QID}/report", json={"text": "The explanation does not match."})
    assert admin.get("/api/admin/summary").json()["reports"] == {"open": 1}
    rid = admin.get("/api/admin/reports").json()[0]["id"]
    done = admin.post(f"/api/admin/reports/{rid}/decide", json={"decision": "rejected", "note": "It is fine."}).json()
    assert done["status"] == "resolved" and done["decision"] == "rejected" and done["owner_note"] == "It is fine."
    assert admin.get("/api/admin/reports").json() == []
    assert len(admin.get("/api/admin/reports?status=rejected").json()) == 1
    assert admin.get("/api/admin/summary").json()["reports"] == {"open": 0}
    assert admin.post("/api/admin/reports/999/decide", json={"decision": "accepted"}).status_code == 404


def test_reports_and_marks_belong_to_the_right_people(rich, client, parent, anon, admin):
    client.post(f"/api/questions/{QID}/report", json={"text": "This looks wrong to me."})
    assert parent.get("/api/admin/reports").status_code == 403
    assert client.get("/api/admin/reports").status_code == 403
    assert anon.get("/api/admin/reports").status_code == 401
    assert parent.put(f"/api/questions/{QID}/marks/revisit").status_code == 403
    assert anon.put(f"/api/questions/{QID}/marks/revisit").status_code == 401
    assert admin.put(f"/api/questions/{QID}/marks/revisit").status_code == 403


def test_a_parent_sees_the_marks_in_a_childs_round(rich, client, parent):
    client.put(f"/api/questions/{QID}/marks/dont_know")
    r = start(client, chapter_keys=[SS1]).json()
    finish_all(client, r)
    [kid] = parent.get("/api/parent/children").json()
    items = parent.get(f"/api/parent/children/{kid['id']}/rounds/{r['round_id']}").json()["items"]
    assert next(i for i in items if i["id"] == QID)["my_marks"] == ["dont_know"]


def test_removing_a_child_removes_their_marks_and_reports(rich, client, parent, settings):
    from .conftest import PASSWORD

    client.put(f"/api/questions/{QID}/marks/favourite")
    client.post(f"/api/questions/{QID}/report", json={"text": "This looks wrong to me."})
    [kid] = parent.get("/api/parent/children").json()
    res = parent.post(f"/api/parent/children/{kid['id']}/delete", json={"parent_password": PASSWORD, "confirm_name": kid["first_name"]})
    assert res.status_code == 200, res.text
    conn = sqlite3.connect(settings.db_path)
    assert conn.execute("SELECT COUNT(*) FROM question_marks").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM question_feedback").fetchone()[0] == 0
    conn.close()


# ---- a pasted list of topics ----------------------------------------------------------------

def test_topic_list_is_matched_to_chapters_of_one_subject(rich, client):
    r = client.post("/api/topics/match", json={"subject": "social-science", "text": "Second Chapter; chapter 1; Volcanoes"})
    assert r.status_code == 200
    body = r.json()
    assert [m["chapter_no"] for m in body["matched"]] == [1, 2]
    assert body["not_found"] == ["Volcanoes"]
    maths = client.post("/api/topics/match", json={"subject": "maths", "text": "fractions"}).json()
    assert [m["key"] for m in maths["matched"]] == [MA1]
    # a chapter of another subject is never matched
    assert client.post("/api/topics/match", json={"subject": "maths", "text": "Second Chapter"}).json()["matched"] == []


def test_topic_list_rules(rich, client, parent, anon):
    assert client.post("/api/topics/match", json={"subject": "art", "text": "x"}).status_code == 422
    assert client.post("/api/topics/match", json={"subject": "maths", "text": "   "}).status_code == 422
    assert client.post("/api/topics/match", json={"subject": "maths", "text": "x" * 20_001}).status_code == 422
    assert parent.post("/api/topics/match", json={"subject": "maths", "text": "fractions"}).status_code == 403
    assert anon.post("/api/topics/match", json={"subject": "maths", "text": "fractions"}).status_code == 401


# ---- progress by subject --------------------------------------------------------------------

def test_progress_by_subject_and_overall(rich, client, parent):
    finish_all(client, start(client, chapter_keys=[SS2]).json())      # social science: 6 answers, all A
    finish_all(client, start(client, chapter_keys=[MA1], difficulty="easy").json())  # maths: 1 answer

    overall = client.get("/api/progress").json()
    assert overall["subject"] is None and overall["answers"] == 7
    names = {s["subject"]: s for s in overall["subjects"]}
    assert set(names) == {"social-science", "maths"}
    assert names["maths"]["answers"] == 1 and names["maths"]["practice_count"] == 3 and names["maths"]["seen"] == 1
    assert names["social-science"]["answers"] == 6 and names["social-science"]["seen"] == 6
    assert {c["subject"] for c in overall["chapters"]} == {"social-science", "maths"}
    assert len(overall["history"]) == 2

    maths = client.get("/api/progress?subject=maths").json()
    assert maths["subject"] == "maths" and maths["answers"] == 1
    assert {c["subject"] for c in maths["chapters"]} == {"maths"}
    assert [h["subject"] for h in maths["history"]] == ["maths"]
    assert len(maths["subjects"]) == 2  # the tabs always list every subject
    assert sum(d["answers"] for d in maths["activity"]) == 1

    [kid] = parent.get("/api/parent/children").json()
    seen = parent.get(f"/api/parent/children/{kid['id']}/progress?subject=social-science").json()
    assert seen["answers"] == 6 and {c["subject"] for c in seen["chapters"]} == {"social-science"}
    assert client.get("/api/progress?subject=art").status_code == 422


def test_a_multi_topic_round_counts_for_each_chapter_in_it(rich, client):
    r = start(client, chapter_keys=[SS1, SS2]).json()
    finish_all(client, r)  # every answer "A": right where A is the answer
    p = client.get("/api/progress?subject=social-science").json()
    by = {c["key"]: c for c in p["chapters"]}
    assert by[SS1]["rounds"] == 1 and by[SS2]["rounds"] == 1
    assert by[SS2]["best_percent"] == 100 and by[SS1]["best_percent"] is not None
    assert len(p["history"]) == 1 and p["history"][0]["kind"] == "custom"


# ---- the upgrade ----------------------------------------------------------------------------

def test_upgrading_from_v8_keeps_rounds_and_answers(tmp_path):
    path = tmp_path / "old.db"
    raw = sqlite3.connect(path)
    for i, step in enumerate(db.MIGRATIONS[:8], 1):
        raw.executescript(step)
        raw.execute(f"PRAGMA user_version = {i}")
    raw.execute(
        "INSERT INTO rounds (id, chapter_key, kind, question_ids, started_at, finished_at)"
        " VALUES (1, 'g6-maths-ch01', 'chapter', '[\"a\"]', '2026-01-01T00:00:00+00:00', '2026-01-01T00:05:00+00:00')")
    raw.execute("INSERT INTO rounds (id, chapter_key, kind, parent_round_id, question_ids, started_at)"
                " VALUES (2, 'g6-maths-ch01', 'retry_wrong', 1, '[\"a\"]', '2026-01-02T00:00:00+00:00')")
    raw.execute("INSERT INTO answers VALUES (1, 'a', 'B', 0, '2026-01-01T00:01:00+00:00')")
    raw.commit()
    raw.close()

    assert db.migrate(path) == len(db.MIGRATIONS)
    assert list(tmp_path.glob("old.db.before-v9-*.bak")), "a copy is saved before the upgrade"
    conn = db.connect(path)
    rows = conn.execute("SELECT id, kind, parent_round_id, scope FROM rounds ORDER BY id").fetchall()
    assert [tuple(r) for r in rows] == [(1, "chapter", None, None), (2, "retry_wrong", 1, None)]
    assert [tuple(r) for r in conn.execute("SELECT round_id, chosen FROM answers")] == [(1, "B")]
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    conn.execute("INSERT INTO rounds (chapter_key, kind, question_ids, started_at, scope)"
                 " VALUES ('x', 'custom', '[]', 'now', '{}')")  # the new kind is allowed
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO rounds (chapter_key, kind, question_ids, started_at) VALUES ('x', 'weird', '[]', 'now')")
    conn.close()
