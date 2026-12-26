"""Add to knowledge base: reading an uploaded paper with the AI, the owner's review, and measuring."""

import json
from dataclasses import replace

import httpx
import pytest
from fastapi.testclient import TestClient

from owlmate_local import ai as ai_module
from owlmate_local import consent, db, knowledge
from owlmate_local.ai import AiError, ClaudeClient
from owlmate_local.app import create_app
from owlmate_local.config import AiSettings
from owlmate_local.qbank import load_bank

from .conftest import FakeAi, paper_result
from .test_admin import make_pdf
from .test_papers import approve, ask, jpg, shared  # noqa: F401  (shared is a fixture)

PAPER = {"kind": "question_paper", "title": "Social science half-yearly", "grade": "6", "subject": "social-science"}
YES = {"send_to_ai": True}


def add_paper(admin, data=b"Q1 Which river is called the Ganga of the South? " * 3, name="paper.txt", **fields):
    r = admin.post("/api/admin/library/files", data={**PAPER, **fields}, files={"file": (name, data)})
    assert r.status_code == 201, r.text
    return r.json()


def read(app, admin, source_id, **body):
    r = admin.post(f"/api/admin/library/{source_id}/ingest", json={**YES, **body})
    if r.status_code == 202:
        app.state.wait_for_jobs()
    return r


def candidates(admin, status="pending"):
    groups = admin.get(f"/api/admin/kb/candidates?status={status}").json()
    return [c for g in groups for c in g["candidates"]]


def by_number(admin, number, status="pending"):
    return next(c for c in candidates(admin, status) if c["number"] == number)


# ---- starting ---------------------------------------------------------------------------------------

def test_status_says_whether_the_key_is_set(admin, ai, client, anon):
    assert admin.get("/api/admin/ai/status").json() == {"configured": True, "model": "fake-model", "max_pages": 40}
    ai.configured = False
    assert admin.get("/api/admin/ai/status").json()["configured"] is False
    assert client.get("/api/admin/ai/status").status_code == 403 and anon.get("/api/admin/ai/status").status_code == 401


def test_only_the_owner_can_start_or_review(app, admin, client, anon):
    s = add_paper(admin)
    for c, code in [(client, 403), (anon, 401)]:
        assert c.post(f"/api/admin/library/{s['id']}/ingest", json=YES).status_code == code
        assert c.get("/api/admin/kb/candidates").status_code == code


def test_the_owner_must_confirm_and_the_key_must_be_set(app, admin, ai):
    s = add_paper(admin)
    r = admin.post(f"/api/admin/library/{s['id']}/ingest", json={})
    assert r.status_code == 422 and "send_to_ai" in r.json()["detail"]["fields"]
    ai.configured = False
    r = admin.post(f"/api/admin/library/{s['id']}/ingest", json=YES)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "ai_not_configured"
    assert ai.calls == []


def test_grade_and_subject_are_needed_and_get_saved(app, admin, ai):
    s = admin.post("/api/admin/library/files", data={"kind": "worksheet", "title": "Sheet"}, files={"file": ("s.txt", b"Some worksheet text. " * 5)}).json()
    r = admin.post(f"/api/admin/library/{s['id']}/ingest", json=YES)
    assert r.status_code == 422 and {"grade", "subject"} <= set(r.json()["detail"]["fields"])
    assert read(app, admin, s["id"], grade=6, subject="social-science").status_code == 202
    item = next(i for i in admin.get("/api/admin/library").json() if i["id"] == s["id"])
    assert item["grade"] == 6 and item["subject"] == "social-science" and item["knowledge"]["status"] == "done"


def test_links_and_unknown_items_cannot_be_read(app, admin):
    link = admin.post("/api/admin/library/links", json={"title": "A page", "url": "https://example.com/page"}).json()
    assert admin.post(f"/api/admin/library/{link['id']}/ingest", json=YES).status_code == 422
    assert admin.post("/api/admin/library/999/ingest", json=YES).status_code == 404


# ---- a reading job ----------------------------------------------------------------------------------

def test_a_paper_is_read_and_its_questions_wait_for_the_owner(app, admin, ai):
    s = add_paper(admin)
    r = read(app, admin, s["id"])
    assert r.status_code == 202 and r.json()["mode"] == "extract" and r.json()["prompt_version"] == knowledge.EXTRACT_VERSION
    assert len(ai.calls) == 1
    system = ai.calls[0]["system"]
    assert "1: Test Chapter" in system and "DATA" in system and "Never copy a student's name" in system
    texts = [b["text"] for b in ai.calls[0]["content"] if b["type"] == "text"]
    assert any(t.startswith("[File 1: Social science half-yearly]") for t in texts)

    job = admin.get(f"/api/admin/library/{s['id']}/ingest").json()
    assert job["status"] == "done" and job["found"] == 5 and job["counts"]["pending"] == 5
    assert (job["model"], job["input_tokens"], job["output_tokens"]) == ("fake-model", 1200, 300)
    assert job["profile"]["marking_notes"].startswith("One mark each")
    assert len(candidates(admin)) == 5
    # nothing reached the question bank yet
    assert admin.get("/api/health").json()["questions"] == 8


def test_candidates_are_cleaned_and_say_what_is_missing(app, admin, ai):
    read(app, admin, add_paper(admin)["id"])
    one, two, three, four, five = (by_number(admin, n) for n in "12345")
    assert one["options"][0]["key"] == "A" and one["problem"] is None and one["answer_from_paper"] is True
    assert two["problem"] is None and two["answer_from_paper"] is False
    assert three["qtype"] == "short" and three["problem"] == "Add the model answer." and len(three["rubric"]) == 2
    assert four["needs_figure"] is True
    assert five["chapter_no"] is None and five["problem"] == "Choose the chapter this belongs to."


def test_approving_puts_a_question_in_the_bank_and_the_files(app, admin, ai, settings):
    s = add_paper(admin)
    read(app, admin, s["id"])
    one = by_number(admin, "1")
    r = admin.post(f"/api/admin/kb/candidates/{one['id']}/approve")
    assert r.status_code == 200 and r.json()["status"] == "approved"
    qid = r.json()["question_id"]
    assert qid.startswith("g6-ss-ch01-mcq-9")
    doc = json.loads((settings.kb_dir / "grade6" / "social-science" / "ch01.json").read_text())
    q = doc["questions"][0]
    assert doc["meta"]["total_questions"] == 1 and q["id"] == qid and q["source"] == "ai_reviewed"
    assert q["correct_answer"] == "A" and q["batch"] == f"paper-{s['id']}" and "from-paper" in q["tags"]
    health = admin.get("/api/health").json()
    assert health["questions"] == 9 and health["problems"] == []
    assert load_bank(settings.data_dir, settings.schema_path, settings.kb_dir).questions[qid]["chapter_title"] == "Test Chapter"
    assert qid not in load_bank(settings.data_dir, settings.schema_path).questions  # data/ itself is untouched


def test_true_false_and_a_missing_explanation_are_handled(app, admin, ai, settings):
    read(app, admin, add_paper(admin)["id"])
    two = by_number(admin, "2")
    q = admin.post(f"/api/admin/kb/candidates/{two['id']}/approve").json()
    stored = json.loads((settings.kb_dir / "grade6" / "social-science" / "ch01.json").read_text())["questions"][0]
    assert q["status"] == "approved" and stored["type"] == "true_false" and stored["correct_answer"] == "A"
    assert [o["text"] for o in stored["options"]] == ["True", "False"] and "Check it" in stored["explanation"]


def test_something_incomplete_cannot_be_approved_until_fixed(app, admin, ai):
    read(app, admin, add_paper(admin)["id"])
    three = by_number(admin, "3")
    r = admin.post(f"/api/admin/kb/candidates/{three['id']}/approve")
    assert r.status_code == 422 and "model answer" in r.json()["detail"]["message"]
    e = admin.patch(f"/api/admin/kb/candidates/{three['id']}", json={"answer": "Rain waters the crops and farming depends on it."})
    assert e.json()["problem"] is None and e.json()["edited"] is True
    assert admin.post(f"/api/admin/kb/candidates/{three['id']}/approve").status_code == 200
    five = by_number(admin, "5")
    assert admin.patch(f"/api/admin/kb/candidates/{five['id']}", json={"chapter_no": 77}).status_code == 422
    assert admin.patch(f"/api/admin/kb/candidates/{five['id']}", json={"chapter_no": 1, "difficulty": "hard"}).json()["problem"] is None


@pytest.mark.parametrize("body,field", [({"difficulty": "extreme"}, "difficulty"), ({"qtype": "essay"}, "qtype"), ({"stem": "  "}, "stem"), ({"bloom_level": "x"}, "bloom_level")])
def test_bad_edits_name_the_field(app, admin, ai, body, field):
    read(app, admin, add_paper(admin)["id"])
    r = admin.patch(f"/api/admin/kb/candidates/{by_number(admin, '1')['id']}", json=body)
    assert r.status_code == 422 and field in r.json()["detail"]["fields"]


def test_reject_restore_and_take_back(app, admin, ai, settings):
    read(app, admin, add_paper(admin)["id"])
    one = by_number(admin, "1")
    assert admin.post(f"/api/admin/kb/candidates/{one['id']}/reject").json()["status"] == "rejected"
    assert admin.post(f"/api/admin/kb/candidates/{one['id']}/reject").status_code == 409
    assert admin.post(f"/api/admin/kb/candidates/{one['id']}/reopen").json()["status"] == "pending"
    qid = admin.post(f"/api/admin/kb/candidates/{one['id']}/approve").json()["question_id"]
    assert admin.post(f"/api/admin/kb/candidates/{one['id']}/approve").status_code == 409
    assert admin.patch(f"/api/admin/kb/candidates/{one['id']}", json={"stem": "Changed question text here"}).status_code == 409
    assert admin.get("/api/health").json()["questions"] == 9
    back = admin.post(f"/api/admin/kb/candidates/{one['id']}/reopen").json()
    assert back["status"] == "pending" and back["question_id"] is None
    assert admin.get("/api/health").json()["questions"] == 8
    assert json.loads((settings.kb_dir / "grade6" / "social-science" / "ch01.json").read_text())["questions"] == []
    assert qid not in json.dumps(json.loads((settings.kb_dir / "grade6" / "social-science" / "ch01.json").read_text()))


def test_approve_all_ready_skips_pictures_and_incomplete_ones(app, admin, ai):
    s = add_paper(admin)
    job_id = read(app, admin, s["id"]).json()["id"]
    r = admin.post(f"/api/admin/kb/jobs/{job_id}/approve-ready").json()
    assert r == {"approved": 2, "left": 3}
    assert {c["number"] for c in candidates(admin)} == {"3", "4", "5"}
    assert admin.post("/api/admin/kb/jobs/999/approve-ready").status_code == 404


def test_an_approved_question_can_be_practised(app, admin, ai, parent, client):
    read(app, admin, add_paper(admin)["id"])
    admin.post(f"/api/admin/kb/jobs/{admin.get('/api/admin/library').json()[0]['knowledge']['id']}/approve-ready")
    chapters = client.get("/api/chapters").json()
    ch1 = next(c for c in chapters if c["chapter_no"] == 1)
    assert ch1["practice_count"] == 4 + 2  # the 3 mcq and 1 true/false already there, plus the two approved


# ---- what is sent, and when -------------------------------------------------------------------------

def test_a_pdf_is_sent_as_a_pdf_with_its_page_range(app, admin, ai):
    s = add_paper(admin, data=make_pdf("Section A questions about rivers and mountains"), name="paper.pdf")
    read(app, admin, s["id"], page_from=1, page_to=1)
    doc = next(b for b in ai.calls[0]["content"] if b["type"] == "document")
    assert doc["source"]["media_type"] == "application/pdf" and doc["source"]["data"]
    assert admin.get(f"/api/admin/library/{s['id']}/ingest").json()["pages_sent"] == 1


def test_bad_page_ranges_are_refused(app, admin, ai):
    s = add_paper(admin, data=make_pdf("Only one page here for the paper to be read"), name="p.pdf")
    assert admin.post(f"/api/admin/library/{s['id']}/ingest", json={**YES, "page_from": 3, "page_to": 2}).status_code == 422
    assert read(app, admin, s["id"], page_from=4).status_code == 202
    job = admin.get(f"/api/admin/library/{s['id']}/ingest").json()
    assert job["status"] == "failed" and "doesn't fit" in job["error"] and ai.calls == []
    txt = add_paper(admin, data=b"Plain text about maps. " * 5, name="t.txt", title="Text")
    assert admin.post(f"/api/admin/library/{txt['id']}/ingest", json={**YES, "page_from": 1}).status_code == 422


def test_pictures_of_one_paper_are_read_together_in_page_order(app, admin, ai):
    ids = []
    for page, n in [(2, 20), (1, 10)]:
        r = admin.post("/api/admin/library/files", data={**PAPER, "via": "camera", "capture_batch": "b" * 12, "page_no": str(page), "title": f"Paper, page {page}"},
                       files={"file": (f"p{page}.jpg", jpg(n))})
        ids.append(r.json()["id"])
    r = read(app, admin, ids[0])
    assert r.status_code == 202 and sorted(r.json()["source_ids"]) == sorted(ids)
    assert len(ai.calls) == 1
    labels = [b["text"] for b in ai.calls[0]["content"] if b["type"] == "text" and b["text"].startswith("[File")]
    assert labels == ["[File 1: Paper, page 1]", "[File 2: Paper, page 2]"]
    assert sum(b["type"] == "image" for b in ai.calls[0]["content"]) == 2
    assert all(i["knowledge"]["status"] == "done" for i in admin.get("/api/admin/library").json())


def test_too_many_pages_are_refused_before_anything_is_sent(settings, mailer, ai):
    app = create_app(replace(settings, ai=AiSettings(api_key="k", max_pages=1)), mailer=mailer, ai=ai)
    from .conftest import make_admin, ADMIN_EMAIL, ADMIN_PASSWORD
    make_admin(settings)
    admin = TestClient(app)
    admin.post("/api/session/admin", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    for page in (1, 2):
        admin.post("/api/admin/library/files", data={**PAPER, "capture_batch": "c" * 12, "page_no": str(page), "title": f"P{page}"}, files={"file": (f"p{page}.jpg", jpg(page))})
    first = admin.get("/api/admin/library").json()[-1]
    admin.post(f"/api/admin/library/{first['id']}/ingest", json=YES)
    app.state.wait_for_jobs()
    job = admin.get(f"/api/admin/library/{first['id']}/ingest").json()
    assert job["status"] == "failed" and "more than 1 pages" in job["error"] and ai.calls == []


def test_a_material_job_writes_new_questions_not_copies(app, admin, ai):
    s = admin.post("/api/admin/library/files", data={"kind": "notes", "title": "Rivers notes", "grade": "6", "subject": "social-science"},
                   files={"file": ("n.txt", b"Rivers carry water and silt to the plains. " * 5)}).json()
    r = read(app, admin, s["id"])
    assert r.json()["mode"] == "material" and r.json()["prompt_version"] == knowledge.MATERIAL_VERSION
    assert "NEW practice questions" in ai.calls[0]["system"]


def test_a_failed_job_says_why_and_can_be_tried_again(app, admin, ai):
    s = add_paper(admin)
    ai.error = "Anthropic refused the API key."
    read(app, admin, s["id"])
    job = admin.get(f"/api/admin/library/{s['id']}/ingest").json()
    assert job["status"] == "failed" and job["error"] == "Anthropic refused the API key." and job["found"] == 0
    ai.error = None
    assert read(app, admin, s["id"]).status_code == 202
    assert admin.get(f"/api/admin/library/{s['id']}/ingest").json()["status"] == "done"


def test_a_surprise_error_still_ends_the_job(app, admin, ai):
    ai.result = {"profile": "oops", "questions": "not a list"}
    s = add_paper(admin)
    read(app, admin, s["id"])
    job = admin.get(f"/api/admin/library/{s['id']}/ingest").json()
    assert job["status"] == "done" and job["found"] == 0


def test_a_file_already_being_read_is_not_started_twice(app, admin, ai, settings):
    s = add_paper(admin)
    with db.session(settings.db_path) as conn:
        conn.execute("INSERT INTO ingest_jobs (source_id, source_ids, mode, status, created_at) VALUES (?, ?, 'extract', 'running', 'now')", (s["id"], json.dumps([s["id"]])))
    r = admin.post(f"/api/admin/library/{s['id']}/ingest", json=YES)
    assert r.status_code == 409 and "already being read" in r.json()["detail"]


def test_a_restart_ends_jobs_that_were_in_progress(settings, mailer, ai):
    app = create_app(settings, mailer=mailer, ai=ai)
    with db.session(settings.db_path) as conn:
        conn.execute("INSERT INTO content_sources (kind, title, status, created_at) VALUES ('notes', 'x', 'text_ready', 'now')")
        conn.execute("INSERT INTO ingest_jobs (source_id, source_ids, mode, status, created_at) VALUES (1, '[1]', 'extract', 'running', 'now')")
    create_app(settings, mailer=mailer, ai=ai)
    with db.session(settings.db_path) as conn:
        row = conn.execute("SELECT status, error FROM ingest_jobs").fetchone()
    assert row["status"] == "failed" and "restarted" in row["error"]


def test_removing_the_file_removes_its_waiting_questions(app, admin, ai):
    s = add_paper(admin)
    read(app, admin, s["id"])
    assert admin.delete(f"/api/admin/library/{s['id']}").status_code == 204
    assert candidates(admin) == []


# ---- a parent's files need the parent's own agreement -----------------------------------------------

def test_a_parents_file_needs_their_agreement_to_ai_reading(shared, admin, app, ai, settings):
    up = shared.post("/api/parent/library/uploads", data={**PAPER, "title": "Priya's paper"}, files={"file": ("p.txt", b"Parent's worksheet text. " * 5)})
    assert up.status_code == 201
    sid = up.json()["id"]
    assert read(app, admin, sid).status_code == 202 and len(ai.calls) == 1  # agreed to the current wording

    with db.session(settings.db_path) as conn:
        conn.execute("UPDATE library_access SET consent_version = '2026-12-25.2'")  # agreed before AI reading was in the wording
    again = admin.post(f"/api/admin/library/{sid}/ingest", json=YES)
    assert again.status_code == 409 and again.json()["detail"]["code"] == "parent_consent_old" and len(ai.calls) == 1

    with db.session(settings.db_path) as conn:
        conn.execute("UPDATE library_access SET consent_version = ?, status = 'revoked'", (consent.VERSION,))
    assert admin.post(f"/api/admin/library/{sid}/ingest", json=YES).status_code == 409 and len(ai.calls) == 1


def test_the_consent_wording_names_the_ai_service(parent):
    s = parent.get("/api/parent/library/access").json()["consent"]
    assert [c["id"] for c in s["checks"]] == ["may_share", "may_use", "may_ai"]
    assert "Anthropic" in " ".join(s["paragraphs"]) and any("AI service" in c["text"] for c in s["checks"])


# ---- cleaning, converting and measuring -------------------------------------------------------------

def test_clean_result_copes_with_rubbish():
    profile, found = knowledge.clean_result({"profile": None, "questions": [
        {"stem": "  ", "type": "mcq"}, "nonsense", {"stem": "Real question here?", "type": "weird", "difficulty": "x", "confidence": 7,
                                                     "chapter_no": 3, "marks": "two", "options": "no"}]}, {3})
    assert profile["sections"] == [] and len(found) == 1
    q = found[0]
    assert (q["qtype"], q["difficulty"], q["confidence"], q["chapter_no"], q["marks"], q["options"]) == ("short", "medium", 1.0, 3, None, [])


def test_too_many_questions_are_capped():
    _, found = knowledge.clean_result({"questions": [{"stem": f"Question number {i}?"} for i in range(400)]}, set())
    assert len(found) == knowledge.MAX_CANDIDATES


def test_score_measures_agreement_with_a_paper_marked_by_hand():
    expected = [
        {"stem": "Which river is called the Ganga of the South?", "type": "mcq", "answer": "A", "difficulty": "easy", "marks": 1, "chapter_no": 1},
        {"stem": "Explain why the monsoon matters to farmers.", "type": "short", "difficulty": "hard", "marks": 3, "chapter_no": 1},
        {"stem": "A question the AI never found at all.", "type": "mcq", "answer": "B", "difficulty": "easy", "marks": 1, "chapter_no": 2},
    ]
    found = [
        {"stem": "Which river is called the 'Ganga of the South'?", "qtype": "mcq", "answer": "a", "difficulty": "medium", "marks": 1, "chapter_no": 1},
        {"stem": "Explain why monsoon matters to Indian farmers.", "qtype": "mcq", "answer": None, "difficulty": "hard", "marks": 2, "chapter_no": 2},
        {"stem": "An extra question that was not on the paper.", "qtype": "short", "difficulty": "easy", "marks": 1, "chapter_no": 1},
    ]
    s = knowledge.score(expected, found)
    assert (s["expected"], s["found"], s["matched"]) == (3, 3, 2)
    assert s["recall"] == 0.667 and s["precision"] == 0.667
    assert s["type_agreement"] == 0.5 and s["answer_agreement"] == 1.0
    assert s["difficulty_exact"] == 0.5 and s["difficulty_within_one"] == 1.0
    assert s["marks_agreement"] == 0.5 and s["chapter_agreement"] == 0.5


def test_score_with_nothing_to_compare():
    s = knowledge.score([], [])
    assert s["recall"] is None and s["matched"] == 0


# ---- the Claude client ------------------------------------------------------------------------------

def client_with(handler, key="sk-secret-key-123"):
    return ClaudeClient(AiSettings(api_key=key), httpx.Client(transport=httpx.MockTransport(handler)))


TOOL_REPLY = {"stop_reason": "tool_use", "usage": {"input_tokens": 10, "output_tokens": 5},
              "content": [{"type": "text", "text": "ok"}, {"type": "tool_use", "name": "record_content", "input": {"profile": {}, "questions": []}}]}


def test_the_client_sends_the_key_in_a_header_and_reads_the_tool_answer():
    seen = {}

    def handler(request):
        seen["key"] = request.headers["x-api-key"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=TOOL_REPLY)

    out, usage = client_with(handler).call(system="s", content=[{"type": "text", "text": "hi"}], tool=knowledge.TOOL)
    assert out == {"profile": {}, "questions": []} and usage == {"input_tokens": 10, "output_tokens": 5}
    assert seen["key"] == "sk-secret-key-123" and "sk-secret-key-123" not in json.dumps(seen["body"])
    assert seen["body"]["tool_choice"] == {"type": "tool", "name": "record_content"}


@pytest.mark.parametrize("status,words", [(401, "refused the API key"), (403, "refused the API key"), (413, "too much"), (400, "error 400")])
def test_client_errors_are_readable_and_never_show_the_key(status, words):
    with pytest.raises(AiError) as e:
        client_with(lambda r: httpx.Response(status, json={"error": {"message": "bad request body"}})).call(system="s", content=[], tool=knowledge.TOOL)
    assert words in str(e.value) and "sk-secret-key-123" not in str(e.value)


def test_a_busy_service_is_retried_then_reported(monkeypatch):
    monkeypatch.setattr(ai_module.time, "sleep", lambda s: None)
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(529, json={})

    with pytest.raises(AiError, match="busy"):
        client_with(handler).call(system="s", content=[], tool=knowledge.TOOL)
    assert len(calls) == 3
    n = []

    def flaky(request):
        n.append(1)
        return httpx.Response(429, json={}) if len(n) == 1 else httpx.Response(200, json=TOOL_REPLY)

    assert client_with(flaky).call(system="s", content=[], tool=knowledge.TOOL)[1]["output_tokens"] == 5


def test_other_client_failures(monkeypatch):
    monkeypatch.setattr(ai_module.time, "sleep", lambda s: None)
    with pytest.raises(AiError, match="too long"):
        client_with(lambda r: httpx.Response(200, json={**TOOL_REPLY, "stop_reason": "max_tokens"})).call(system="s", content=[], tool=knowledge.TOOL)
    with pytest.raises(AiError, match="expected form"):
        client_with(lambda r: httpx.Response(200, json={"content": [{"type": "text", "text": "no tool"}]})).call(system="s", content=[], tool=knowledge.TOOL)

    def down(request):
        raise httpx.ConnectError("no network")

    with pytest.raises(AiError, match="Couldn't reach Anthropic"):
        client_with(down).call(system="s", content=[], tool=knowledge.TOOL)
    with pytest.raises(AiError, match="isn't set"):
        ClaudeClient(AiSettings()).call(system="s", content=[], tool=knowledge.TOOL)


def test_the_key_is_never_shown_in_the_settings_text():
    assert "sk-secret" not in repr(AiSettings(api_key="sk-secret-key-123"))


def test_settings_read_the_key_and_limits_from_the_config_file(tmp_path, monkeypatch):
    cfg = tmp_path / "config.env"
    cfg.write_text("OWLMATE_ANTHROPIC_KEY=sk-from-file\nOWLMATE_ANTHROPIC_MODEL=claude-test\nOWLMATE_AI_MAX_PAGES=500\n")
    monkeypatch.setenv("OWLMATE_CONFIG", str(cfg))
    from owlmate_local.config import Settings
    s = Settings.from_env()
    assert (s.ai.api_key, s.ai.model, s.ai.max_pages, s.ai.configured) == ("sk-from-file", "claude-test", 100, True)


# ---- measuring against hand-marked papers -----------------------------------------------------------

def test_evaluate_scores_each_hand_marked_paper(tmp_path):
    from owlmate_local.qbank import SUBJECT_NAMES

    folder = tmp_path / "golden"
    folder.mkdir()
    (folder / "paper.txt").write_text("Social science half-yearly paper, questions about rivers. " * 3)
    (folder / "paper.expected.json").write_text(json.dumps({
        "file": "paper.txt", "grade": 6, "subject": "social-science",
        "questions": [
            {"stem": "Which river is called the Ganga of the South?", "type": "mcq", "answer": "A", "difficulty": "easy", "marks": 1, "chapter_no": 1},
            {"stem": "True or false: the Himalayas are a young fold mountain range.", "type": "true_false", "answer": "A", "difficulty": "easy", "marks": 1, "chapter_no": 1},
            {"stem": "Explain why the monsoon matters to Indian farmers.", "type": "short", "difficulty": "hard", "marks": 3, "chapter_no": 1},
        ]}))
    (folder / "lost.expected.json").write_text(json.dumps({"file": "missing.pdf", "grade": 6, "subject": "maths", "questions": []}))
    result = knowledge.evaluate(FakeAi(), folder, chapters_for=lambda g, s: [(1, "Test Chapter")], subject_names=SUBJECT_NAMES)
    good = next(p for p in result["papers"] if p["paper"] == "paper.expected.json")
    assert (good["expected"], good["matched"], good["recall"], good["precision"]) == (3, 3, 1.0, 0.6)
    assert good["answer_agreement"] == 1.0 and good["difficulty_exact"] == 0.667 and good["marks_agreement"] == 1.0
    assert "missing.pdf" in next(p for p in result["papers"] if p["paper"] == "lost.expected.json")["error"]
    assert result["overall"]["papers"] == 1 and result["overall"]["recall"] == 1.0
    assert (result["model"], result["prompt_version"]) == ("fake-model", knowledge.EXTRACT_VERSION)


def test_the_eval_command_needs_a_key_and_papers(settings, tmp_path, capsys):
    from owlmate_local import __main__ as cli

    no_key = replace(settings, ai=AiSettings())
    assert cli.eval_extract(no_key, str(tmp_path)) == 1 and "key isn't set" in capsys.readouterr().out
    assert cli.eval_extract(settings, str(tmp_path)) == 1 and "No hand-marked papers" in capsys.readouterr().out


def test_upgrading_from_v13_adds_the_reading_tables(tmp_path):
    import sqlite3

    path = tmp_path / "old.db"
    raw = sqlite3.connect(path)
    for i, step in enumerate(db.MIGRATIONS[:13], 1):
        raw.executescript(step)
        raw.execute(f"PRAGMA user_version = {i}")
    raw.execute("INSERT INTO content_sources (kind, title, status, created_at) VALUES ('textbook', 'Old book', 'text_ready', 'now')")
    raw.commit()
    raw.close()
    assert db.migrate(path) == len(db.MIGRATIONS) >= 14
    conn = sqlite3.connect(path)
    assert conn.execute("SELECT COUNT(*) FROM ingest_jobs").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM kb_candidates").fetchone()[0] == 0
    assert conn.execute("SELECT title FROM content_sources").fetchone()[0] == "Old book"
