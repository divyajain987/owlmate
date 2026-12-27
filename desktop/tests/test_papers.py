"""Parents adding to the content library: consent, the owner's approval, uploads and camera photos."""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from owlmate_local import consent, db

from .conftest import sign_up
from .test_admin import make_pdf

BOTH = ["may_share", "may_use", "may_ai"]


def png(n: int = 0) -> bytes:
    return b"\x89PNG\r\n\x1a\n" + f"picture {n}".encode() * 5


def jpg(n: int = 0) -> bytes:
    return b"\xff\xd8\xff\xe0" + f"photo {n}".encode() * 5


PAPER = {"kind": "question_paper", "grade": "6", "subject": "maths", "title": "Maths half-yearly 2025",
         "exam_year": "2025", "exam_name": "Half-yearly", "school": "Test Public School", "total_marks": "80",
         "has_answer_key": "yes"}


def upload(c, data: bytes, name="paper.png", **fields):
    return c.post("/api/parent/library/uploads", data={**PAPER, **fields}, files={"file": (name, data)})


def ask(parent, agreed=BOTH):
    return parent.post("/api/parent/library/access", json={"agreed": agreed})


def approve(admin, parent_id=1, action="approve", note=""):
    return admin.post(f"/api/admin/library/access/{parent_id}", json={"action": action, "note": note})


def pid(parent):
    return parent.get("/api/me").json()["profile"]["id"]


# ---- consent ------------------------------------------------------------------------------------

def test_a_new_parent_sees_the_consent_wording_and_cannot_upload(parent, client):
    s = parent.get("/api/parent/library/access").json()
    assert s["status"] is None and s["can_request"] is True and s["can_upload"] is False
    assert s["consent"]["version"] == consent.VERSION and [c["id"] for c in s["consent"]["checks"]] == BOTH
    assert "AI service" in " ".join(s["consent"]["paragraphs"]) and "withdraw" in " ".join(s["consent"]["paragraphs"])
    assert upload(parent, png()).status_code == 403


@pytest.mark.parametrize("agreed", [[], ["may_share"], ["may_use"], ["may_share", "may_use"], ["may_ai"], ["something_else"]])
def test_both_boxes_must_be_ticked(parent, client, agreed):
    r = ask(parent, agreed)
    assert r.status_code == 422 and "agreed" in r.json()["detail"]["fields"]
    assert parent.get("/api/parent/library/access").json()["status"] is None


def test_the_answer_is_saved_with_the_exact_wording(parent, client, admin, settings):
    s = ask(parent).json()
    assert s["status"] == "requested" and s["consent_current"] and s["can_upload"] is False
    conn = sqlite3.connect(settings.db_path)
    row = conn.execute("SELECT status, consent_version, consent_text, consented_at FROM library_access").fetchone()
    assert row[0] == "requested" and row[1] == consent.VERSION and row[2] == consent.text() and row[3]
    assert "Add to OwlMate's content library" in row[2] and "[x] I agree that OwlMate may use" in row[2]
    assert [r[0] for r in conn.execute("SELECT event FROM library_access_log")] == ["consented"]
    conn.close()
    [req] = admin.get("/api/admin/library/access").json()
    assert req["name"] == "Priya Test" and req["email"] == "priya@example.com" and req["children"] == 1
    assert req["status"] == "requested" and req["consent_text"] == consent.text() and req["history"][0]["event"] == "consented"


def test_asking_twice_changes_nothing(parent, client, admin):
    ask(parent)
    ask(parent)
    [req] = admin.get("/api/admin/library/access").json()
    assert len(req["history"]) == 1


# ---- the owner decides ---------------------------------------------------------------------------

def test_only_an_approved_parent_can_share(parent, client, admin):
    ask(parent)
    assert upload(parent, png()).status_code == 403            # asked, not yet approved
    assert admin.get("/api/admin/summary").json()["library"]["access_requests"] == 1
    assert approve(admin, note="Welcome").json() == {"parent_id": 1, "status": "approved"}
    assert admin.get("/api/admin/summary").json()["library"]["access_requests"] == 0
    s = parent.get("/api/parent/library/access").json()
    assert s["status"] == "approved" and s["can_upload"] is True and s["owner_note"] == "Welcome"
    assert upload(parent, png()).status_code == 201


def test_denied_and_revoked_parents_cannot_share_or_ask_again(parent, client, admin):
    ask(parent)
    assert approve(admin, action="deny", note="Not now").json()["status"] == "denied"
    assert upload(parent, png()).status_code == 403
    assert ask(parent).status_code == 409
    assert approve(admin).json()["status"] == "approved"         # the owner can change their mind
    assert upload(parent, png(1)).status_code == 201
    assert approve(admin, action="revoke", note="Too many").json()["status"] == "revoked"
    assert upload(parent, png(2)).status_code == 403
    assert parent.get("/api/parent/library/access").json()["owner_note"] == "Too many"
    assert [h["event"] for h in admin.get("/api/admin/library/access").json()[0]["history"]] == [
        "consented", "denied", "approved", "revoked"]


@pytest.mark.parametrize("first, action", [("requested", "revoke"), ("approved", "deny"), ("approved", "approve")])
def test_decisions_only_make_sense_from_the_right_state(parent, client, admin, first, action):
    ask(parent)
    if first == "approved":
        approve(admin)
    assert approve(admin, action=action).status_code == 409


def test_unknown_parent_and_wrong_people(parent, client, admin, anon):
    assert approve(admin, parent_id=99).status_code == 404
    ask(parent)
    assert approve(parent).status_code == 403 and approve(client).status_code == 403 and approve(anon).status_code == 401
    assert parent.get("/api/admin/library/access").status_code == 403
    assert anon.get("/api/parent/library/access").status_code == 401 and client.get("/api/parent/library/access").status_code == 403
    assert client.post("/api/parent/library/access", json={"agreed": BOTH}).status_code == 403


def test_a_parent_can_withdraw_and_ask_again(parent, client, admin):
    assert parent.delete("/api/parent/library/access").status_code == 409     # nothing to withdraw yet
    ask(parent)
    approve(admin)
    w = parent.delete("/api/parent/library/access").json()
    assert w["status"] == "withdrawn" and w["can_upload"] is False and w["can_request"] is True
    assert upload(parent, png()).status_code == 403
    assert approve(admin).status_code == 409                                   # nothing left to decide
    again = ask(parent).json()
    assert again["status"] == "requested" and again["owner_note"] is None and again["decided_at"] is None
    assert [h["event"] for h in admin.get("/api/admin/library/access").json()[0]["history"]] == [
        "consented", "approved", "withdrawn", "consented"]


def test_new_wording_means_asking_again(parent, client, admin, monkeypatch):
    ask(parent)
    approve(admin)
    assert upload(parent, png()).status_code == 201
    monkeypatch.setattr(consent, "VERSION", "2027-01-01.1")
    s = parent.get("/api/parent/library/access").json()
    assert s["status"] == "approved" and s["consent_current"] is False and s["can_upload"] is False and s["can_request"] is True
    assert upload(parent, png(1)).status_code == 403
    assert ask(parent, ["may_share"]).status_code == 422
    s = ask(parent).json()
    assert s["status"] == "approved" and s["consent_current"] is True and s["can_upload"] is True
    assert upload(parent, png(2)).status_code == 201
    assert "reconsented" in [h["event"] for h in admin.get("/api/admin/library/access").json()[0]["history"]]


# ---- adding to the library --------------------------------------------------------------------------------

@pytest.fixture
def shared(parent, client, admin):
    ask(parent)
    approve(admin)
    return parent


def test_a_paper_is_saved_with_its_details_and_the_owner_can_see_it(shared, admin):
    r = upload(shared, make_pdf("Maths half-yearly paper 2025. Question one: add 1/2 and 1/4 and show your working."), "paper.pdf", capture_batch="a" * 16).json()
    assert r["kind"] == "question_paper" and r["grade"] == 6 and r["subject"] == "maths" and r["status"] == "text_ready"
    assert (r["exam_year"], r["exam_name"], r["school"], r["total_marks"], r["has_answer_key"], r["via"]) == (
        2025, "Half-yearly", "Test Public School", 80, True, "upload")
    mine = shared.get("/api/parent/library/uploads").json()
    assert [m["id"] for m in mine] == [r["id"]]
    seen = next(x for x in admin.get("/api/admin/library").json() if x["id"] == r["id"])
    assert seen["from_parent"] == "Priya Test" and seen["exam_year"] == 2025 and seen["capture_batch"] == "a" * 16
    assert admin.get(f"/api/admin/library/{r['id']}/file").status_code == 200   # the owner can open it


def test_books_and_notes_can_be_added_too(shared, admin):
    book = upload(shared, make_pdf("Maths textbook chapter one. Fractions are parts of a whole. " * 2), "book.pdf",
                  kind="textbook", title="Maths book", exam_year="", total_marks="").json()
    assert book["kind"] == "textbook" and book["kind_name"] == "Textbook" and book["status"] == "text_ready"
    notes = upload(shared, b"My revision notes on fractions and symmetry.", "notes.txt", kind="notes").json()
    assert notes["kind"] == "notes"
    assert {k["value"] for k in shared.get("/api/parent/library/access").json()["kinds"]} == {
        "question_paper", "worksheet", "textbook", "notes"}
    assert {x["kind"] for x in admin.get("/api/admin/library").json()} == {"textbook", "notes"}


def test_camera_photos_are_pages_of_one_paper(shared, admin):
    for n in (1, 2, 3):
        r = upload(shared, jpg(n), f"capture-{n}.jpg", via="camera", capture_batch="b" * 16, page_no=str(n),
                   title=f"Maths half-yearly 2025, page {n}")
        assert r.status_code == 201 and r.json()["via"] == "camera" and r.json()["status"] == "needs_ocr"
    pages = sorted(m["page_no"] for m in shared.get("/api/parent/library/uploads").json())
    assert pages == [1, 2, 3]
    assert admin.get("/api/admin/summary").json()["library"]["needs_ocr"] == 3


@pytest.mark.parametrize("fields, field", [
    ({"kind": "link"}, "kind"), ({"kind": "bogus"}, "kind"), ({"grade": ""}, "grade"), ({"grade": "13"}, "grade"),
    ({"subject": ""}, "subject"), ({"subject": "art"}, "subject"), ({"exam_year": "1850"}, "exam_year"),
    ({"exam_year": "next year"}, "exam_year"), ({"total_marks": "0"}, "total_marks"), ({"total_marks": "lots"}, "total_marks"),
    ({"has_answer_key": "maybe"}, "has_answer_key"), ({"capture_batch": "not hex!"}, "capture_batch"),
    ({"school": "x" * 121}, "school"), ({"page_no": "0"}, "page_no"),
])
def test_bad_details_name_the_box(shared, fields, field):
    r = upload(shared, png(), **fields)
    assert r.status_code == 422 and field in r.json()["detail"]["fields"], r.text


def test_file_rules(shared):
    assert upload(shared, b"PK\x03\x04\x00\x00zip", "x.zip").status_code == 422        # not a PDF, picture or text
    assert upload(shared, b"", "empty.png").status_code == 422
    assert upload(shared, b"a" * (25 * 1024 * 1024 + 10), "big.txt").status_code == 413
    assert upload(shared, png(7), "ok.png").status_code == 201
    dup = upload(shared, png(7), "again.png")
    assert dup.status_code == 409 and "already been shared" in dup.json()["detail"]["message"]
    assert "“" not in dup.json()["detail"]["message"]                                    # never names someone else's title


def test_a_parent_can_share_only_so_many(shared, settings):
    conn = sqlite3.connect(settings.db_path)
    for i in range(300):
        conn.execute("INSERT INTO content_sources (kind, title, status, created_at, parent_id) VALUES ('worksheet', ?, 'needs_ocr', 'now', 1)", (f"w{i}",))
    conn.commit()
    conn.close()
    assert upload(shared, png()).status_code == 409


def test_a_parent_removes_only_their_own(app, shared, admin, mailer, settings):
    a = upload(shared, png(1)).json()
    owner_item = admin.post("/api/admin/library/files", data={"kind": "notes", "title": "Owner note"}, files={"file": ("n.txt", b"owner text")}).json()
    other = TestClient(app)
    sign_up(other, mailer, email="other@example.com")
    assert other.delete(f"/api/parent/library/uploads/{a['id']}").status_code == 404
    assert shared.delete(f"/api/parent/library/uploads/{owner_item['id']}").status_code == 404
    assert shared.delete(f"/api/parent/library/uploads/{a['id']}").status_code == 204
    assert shared.get("/api/parent/library/uploads").json() == []
    assert not any(settings.library_dir.rglob("*.png"))                                  # the file is gone too
    assert admin.get(f"/api/admin/library/{owner_item['id']}/file").status_code == 200


def test_a_parent_sees_only_their_own_uploads(app, shared, mailer, admin):
    upload(shared, png(1))
    other = TestClient(app)
    sign_up(other, mailer, email="other@example.com")
    ask(other)
    approve(admin, parent_id=2)
    upload(other, png(2))
    assert len(shared.get("/api/parent/library/uploads").json()) == 1 and len(other.get("/api/parent/library/uploads").json()) == 1
    assert len(admin.get("/api/admin/library").json()) == 2


def test_the_owner_can_add_paper_details_and_camera_photos_too(admin):
    r = admin.post("/api/admin/library/files", data={
        "kind": "worksheet", "title": "Fractions sheet", "grade": "6", "subject": "maths", "exam_year": "2024",
        "total_marks": "20", "via": "camera", "capture_batch": "c" * 12, "page_no": "1"}, files={"file": ("c.jpg", jpg(1))})
    assert r.status_code == 201 and r.json()["via"] == "camera" and r.json()["exam_year"] == 2024 and r.json()["from_parent"] is None
    bad = admin.post("/api/admin/library/files", data={"kind": "worksheet", "exam_year": "1800"}, files={"file": ("c.jpg", jpg(2))})
    assert bad.status_code == 422 and "exam_year" in bad.json()["detail"]["fields"]


def test_parent_endpoints_need_a_parent(client, anon, admin):
    for c, code in [(client, 403), (anon, 401), (admin, 403)]:
        assert c.get("/api/parent/library/uploads").status_code == code
        assert upload(c, png()).status_code == code
    assert anon.get("/api/admin/library/access").status_code == 401


def test_upgrading_from_v11_keeps_the_library(tmp_path):
    path = tmp_path / "old.db"
    raw = sqlite3.connect(path)
    for i, step in enumerate(db.MIGRATIONS[:11], 1):
        raw.executescript(step)
        raw.execute(f"PRAGMA user_version = {i}")
    raw.execute("INSERT INTO content_sources (kind, title, status, created_at) VALUES ('textbook', 'Old book', 'text_ready', 'now')")
    raw.commit()
    raw.close()
    assert db.migrate(path) == len(db.MIGRATIONS)
    conn = db.connect(path)
    row = conn.execute("SELECT title, via, parent_id, exam_year, has_answer_key FROM content_sources").fetchone()
    assert tuple(row) == ("Old book", "upload", None, None, None)
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    conn.close()


def test_what_a_parent_added_cannot_be_removed_after_they_withdraw(shared, admin):
    wording = " ".join(shared.get("/api/parent/library/access").json()["consent"]["paragraphs"])
    assert "no longer remove" in wording and "stay in OwlMate" in wording
    mine = upload(shared, make_pdf("A worksheet about fractions with enough text to be kept"), "w.pdf", kind="worksheet").json()
    other = upload(shared, make_pdf("Another worksheet about decimals with enough text to be kept"), "x.pdf", kind="worksheet").json()
    assert shared.delete(f"/api/parent/library/uploads/{other['id']}").status_code == 204  # fine while the consent stands
    assert shared.delete("/api/parent/library/access").status_code in (200, 204)  # withdraw
    r = shared.delete(f"/api/parent/library/uploads/{mine['id']}")
    assert r.status_code == 409 and "can no longer be removed" in r.json()["detail"]
    assert any(x["id"] == mine["id"] for x in admin.get("/api/admin/library").json())  # still in the library
