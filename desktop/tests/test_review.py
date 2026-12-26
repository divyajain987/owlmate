"""Drafted questions stay hidden from students until the app owner approves them."""

import json

from fastapi.testclient import TestClient

from owlmate_local.qbank import load_bank

from .conftest import SCHEMA, add_child

DRAFT = "g6-social-science-ch05"
Q1, Q2, Q3 = (f"g6-ss-ch05-mcq-{n:03d}" for n in (1, 2, 3))


def decide(admin, qid, decision):
    return admin.post(f"/api/admin/review/questions/{qid}", json={"decision": decision})


def child_chapter_keys(client):
    return [c["key"] for c in client.get("/api/chapters").json()]


def test_a_chapter_of_drafts_is_hidden_from_students(client):
    assert DRAFT not in child_chapter_keys(client)
    r = client.post("/api/rounds", json={"chapter_key": DRAFT})
    assert r.status_code == 409  # nothing to practise yet
    assert DRAFT not in [c["key"] for c in client.get("/api/progress").json()["chapters"]]


def test_the_review_overview_counts_drafts_per_chapter(admin):
    o = admin.get("/api/admin/review").json()
    assert o["pending_total"] == 3
    [ch] = o["chapters"]
    assert ch["key"] == DRAFT and (ch["drafts"], ch["pending"], ch["approved"], ch["rejected"]) == (3, 3, 0, 0)
    detail = admin.get(f"/api/admin/review/chapters/{DRAFT}").json()
    assert [q["id"] for q in detail["questions"]] == [Q1, Q2, Q3]
    first = detail["questions"][0]
    assert first["status"] == "pending" and first["correct_answer"] == "A" and first["explanation"]


def test_approving_makes_only_that_question_playable(admin, client):
    assert decide(admin, Q1, "approve").json()["status"] == "approved"
    [ch] = [c for c in client.get("/api/chapters").json() if c["key"] == DRAFT]
    assert ch["practice_count"] == 1 and ch["pending_count"] == 2
    r = client.post("/api/rounds", json={"chapter_key": DRAFT}).json()
    assert [q["id"] for q in r["questions"]] == [Q1]
    assert admin.get("/api/admin/review").json()["pending_total"] == 2


def test_rejecting_keeps_a_question_hidden_and_reset_puts_it_back(admin, client):
    assert decide(admin, Q2, "reject").json()["status"] == "rejected"
    assert DRAFT not in child_chapter_keys(client)
    assert admin.get("/api/admin/review").json()["pending_total"] == 2  # rejected ones are decided
    assert decide(admin, Q2, "reset").json()["status"] == "pending"
    assert admin.get("/api/admin/review").json()["pending_total"] == 3
    assert decide(admin, Q2, "approve").json()["status"] == "approved"
    assert decide(admin, Q2, "reject").json()["status"] == "rejected"  # a decision can be changed
    assert DRAFT not in child_chapter_keys(client)


def test_approve_all_pending_leaves_rejected_ones_alone(admin, client):
    decide(admin, Q3, "reject")
    r = admin.post(f"/api/admin/review/chapters/{DRAFT}/approve-pending")
    assert r.json() == {"approved": 2}
    ids = sorted(q["id"] for q in client.post("/api/rounds", json={"chapter_key": DRAFT}).json()["questions"])
    assert ids == [Q1, Q2]  # the order shown is random
    assert admin.post(f"/api/admin/review/chapters/{DRAFT}/approve-pending").json() == {"approved": 0}


def test_editing_an_approved_question_sends_it_back_for_review(app, admin, client, settings):
    decide(admin, Q1, "approve")
    assert DRAFT in child_chapter_keys(client)

    path = settings.data_dir / "grade6" / "social-science" / "ch05.json"
    doc = json.loads(path.read_text())
    doc["questions"][0]["correct_answer"] = "B"  # the answer key was wrong; fix it
    path.write_text(json.dumps(doc))
    assert TestClient(app).post("/api/reload").status_code == 200  # re-read data/ without restarting

    assert DRAFT not in child_chapter_keys(client)  # the old approval no longer counts
    q = admin.get(f"/api/admin/review/chapters/{DRAFT}").json()["questions"][0]
    assert q["status"] == "pending" and q["changed_since_approved"] and q["correct_answer"] == "B"
    assert decide(admin, Q1, "approve").json()["changed_since_approved"] is False
    assert DRAFT in child_chapter_keys(client)


def test_only_drafts_can_be_decided_on(admin):
    assert decide(admin, "g6-ss-ch01-mcq-001", "approve").status_code == 404  # already curated
    assert decide(admin, "g6-ss-ch99-mcq-001", "approve").status_code == 404
    assert admin.get("/api/admin/review/chapters/g6-social-science-ch01").status_code == 404
    assert admin.post("/api/admin/review/chapters/nope/approve-pending").status_code == 404
    assert admin.post(f"/api/admin/review/questions/{Q1}", json={"decision": "maybe"}).status_code == 422


def test_review_is_for_the_owner_only(anon, client, parent, admin):
    """Nobody else can read the drafts' answers or decide on them: not a visitor, a child or a parent."""
    for method, path in [
        ("get", "/api/admin/review"), ("get", f"/api/admin/review/chapters/{DRAFT}"),
        ("post", f"/api/admin/review/questions/{Q1}"), ("post", f"/api/admin/review/chapters/{DRAFT}/approve-pending"),
        ("post", "/api/admin/review/approve-all"),
    ]:
        kwargs = {"json": {"decision": "approve"}} if "questions" in path else {}
        assert getattr(anon, method)(path, **kwargs).status_code == 401, path
        assert getattr(client, method)(path, **kwargs).status_code == 403, path
        assert getattr(parent, method)(path, **kwargs).status_code == 403, path
        assert "owner" in getattr(parent, method)(path, **kwargs).json()["detail"]
    assert Q1 not in json.dumps(client.get("/api/chapters").json())
    assert admin.get("/api/admin/review").status_code == 200


def test_the_old_parent_review_addresses_are_gone(parent):
    assert parent.get("/api/parent/review").status_code in (404, 405)


def test_progress_counts_only_approved_questions(admin, client):
    decide(admin, Q1, "approve")
    decide(admin, Q2, "approve")
    r = client.post("/api/rounds", json={"chapter_key": DRAFT}).json()
    for q in r["questions"]:
        client.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": q["id"], "chosen": "A"})
    client.post(f"/api/rounds/{r['round_id']}/finish")
    ch = next(c for c in client.get("/api/progress").json()["chapters"] if c["key"] == DRAFT)
    assert ch["practice_count"] == 2 and ch["pending_count"] == 1
    assert sum(t["total"] for t in ch["topics"]) == 2  # the unapproved one isn't in the topic totals


def test_summary_reports_drafts_for_the_check_command(data_dir):
    bank = load_bank(data_dir, SCHEMA)
    s = bank.chapter(DRAFT).summary()
    assert (s["practice_count"], s["pending_count"]) == (0, 3)
    assert bank.chapter(DRAFT).summary({Q1})["practice_count"] == 1


# ---- "mark all as reviewed" ------------------------------------------------------------------------

def test_mark_all_as_reviewed_approves_everything_undecided_but_not_rejected_ones(admin, client):
    decide(admin, Q3, "reject")
    r = admin.post("/api/admin/review/approve-all")
    assert r.json() == {"approved": 2}
    ids = sorted(q["id"] for q in client.post("/api/rounds", json={"chapter_key": DRAFT}).json()["questions"])
    assert ids == [Q1, Q2]  # the rejected one stays hidden (the order shown is random)
    assert admin.post("/api/admin/review/approve-all").json() == {"approved": 0}  # nothing left; safe to repeat
    assert admin.get("/api/admin/review").json()["pending_total"] == 0


def test_bulk_approvals_are_marked_so_they_can_be_told_from_ones_that_were_read(admin, client):
    decide(admin, Q1, "approve")                               # read and approved one by one
    admin.post("/api/admin/review/approve-all")                # the rest in bulk
    qs = {q["id"]: q for q in admin.get(f"/api/admin/review/chapters/{DRAFT}").json()["questions"]}
    assert qs[Q1]["approved_in_bulk"] is False
    assert qs[Q2]["approved_in_bulk"] is True and qs[Q3]["approved_in_bulk"] is True
    ov = admin.get("/api/admin/review").json()
    assert ov["approved_in_bulk_total"] == 2 and ov["chapters"][0]["approved_in_bulk"] == 2
    assert admin.get("/api/admin/summary").json()["review"]["approved_in_bulk"] == 2

    # reading one afterwards makes it a proper review; undoing returns it to "to review"
    assert decide(admin, Q2, "approve").json()["approved_in_bulk"] is False
    assert decide(admin, Q3, "reset").json()["status"] == "pending"
    assert admin.get("/api/admin/review").json()["approved_in_bulk_total"] == 0


def test_approving_a_whole_chapter_is_also_a_bulk_approval(admin):
    admin.post(f"/api/admin/review/chapters/{DRAFT}/approve-pending")
    assert admin.get("/api/admin/review").json()["approved_in_bulk_total"] == 3


def test_an_edited_question_loses_its_bulk_approval_too(app, admin, client, settings):
    admin.post("/api/admin/review/approve-all")
    path = settings.data_dir / "grade6" / "social-science" / "ch05.json"
    doc = json.loads(path.read_text())
    doc["questions"][0]["explanation"] = "A better explanation of the answer."
    path.write_text(json.dumps(doc))
    TestClient(app).post("/api/reload")
    q = admin.get(f"/api/admin/review/chapters/{DRAFT}").json()["questions"][0]
    assert q["status"] == "pending" and q["approved_in_bulk"] is False and q["changed_since_approved"]
    assert [c["practice_count"] for c in client.get("/api/chapters").json() if c["key"] == DRAFT] == [2]


# ---- the terminal command -------------------------------------------------------------------------

def run_approve_all(monkeypatch, settings, typed):
    from owlmate_local import __main__ as cli

    answers = iter(typed)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(answers))
    return cli.approve_all(settings)


def review_rows(settings):
    import sqlite3

    conn = sqlite3.connect(settings.db_path)
    rows = conn.execute("SELECT question_id, status, method, admin_id FROM question_reviews ORDER BY question_id").fetchall()
    conn.close()
    return rows


def test_terminal_approve_all_needs_the_exact_confirmation(monkeypatch, settings, app, admin):
    assert run_approve_all(monkeypatch, settings, ["yes"]) == 1
    assert review_rows(settings) == []  # nothing changed


def test_terminal_approve_all_marks_bulk_attributes_the_owner_and_keeps_rejections(monkeypatch, settings, app, admin):
    decide(admin, Q2, "reject")
    decide(admin, Q1, "approve")
    assert run_approve_all(monkeypatch, settings, ["APPROVE ALL"]) == 0
    rows = {r[0]: r[1:] for r in review_rows(settings)}
    assert rows[Q1][:2] == ("approved", "reviewed")          # read by hand earlier: stays "reviewed"
    assert rows[Q2][:2] == ("rejected", "reviewed")          # stays rejected
    assert rows[Q3] == ("approved", "bulk", 1)               # bulk, attributed to the owner
    assert run_approve_all(monkeypatch, settings, []) == 0   # nothing left: it doesn't even ask


def test_upgrading_to_v8_keeps_earlier_approvals_as_read(settings, mailer):
    import sqlite3

    from owlmate_local import db
    from owlmate_local.app import create_app

    settings.db_path.parent.mkdir(parents=True)
    conn = sqlite3.connect(settings.db_path)
    for sql in db.MIGRATIONS[:7]:
        conn.executescript(sql)
    conn.execute("PRAGMA user_version = 7")
    conn.execute("INSERT INTO question_reviews (question_id, status, content_hash, decided_at)"
                 " VALUES ('g6-ss-ch05-mcq-001', 'approved', 'h', 'x')")
    conn.commit()
    conn.close()
    create_app(settings, mailer=mailer)
    assert review_rows(settings) == [("g6-ss-ch05-mcq-001", "approved", "reviewed", None)]
