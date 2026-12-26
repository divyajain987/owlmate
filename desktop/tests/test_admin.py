"""The app owner: a separate role, created at the terminal, who reviews questions and owns the library."""

import json
import sqlite3
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from owlmate_local import __main__ as cli
from owlmate_local import db
from owlmate_local.app import create_app
from owlmate_local.students import check_password

from .conftest import ADMIN_EMAIL, ADMIN_PASSWORD, make_admin

# ---- helpers -----------------------------------------------------------------------------------


def make_pdf(text: str) -> bytes:
    """A tiny but valid one-page PDF with real text on it."""
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 144] /Contents 4 0 R"
        b" /Resources << /Font << /F1 5 0 R >> >> >>",
    ]
    stream = f"BT /F1 12 Tf 10 100 Td ({text}) Tj ET".encode()
    objs.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n".encode() + b"0000000000 65535 f \n"
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


def blank_pdf() -> bytes:
    import io

    from pypdf import PdfWriter

    w = PdfWriter()
    w.add_blank_page(width=200, height=200)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


TEXT = "Sound travels as waves, and it needs a medium such as air to move through. " * 2
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 40
JPG = b"\xff\xd8\xff\xe0" + b"\x00" * 40


def upload(admin, content: bytes, name="book.pdf", **fields):
    data = {"kind": "textbook", **fields}
    return admin.post("/api/admin/library/files", data=data, files={"file": (name, content)})


# ---- the owner is a role of its own --------------------------------------------------------------

OWNER_PAGES = [
    ("get", "/api/admin/summary"), ("get", "/api/admin/library"), ("get", "/api/admin/review"),
    ("post", "/api/admin/library/links"), ("get", "/api/admin/library/1/file"), ("delete", "/api/admin/library/1"),
    ("get", "/api/admin/backups"), ("post", "/api/admin/backups"), ("get", "/api/admin/backups/owlmate-x.db"),
    ("post", "/api/admin/review/approve-all"),
]
OTHER_PAGES = [("get", "/api/parent/children"), ("get", "/api/chapters"), ("post", "/api/rounds"), ("get", "/api/progress")]


def test_nobody_but_the_owner_can_use_the_owner_area(anon, client, parent, admin):
    for method, path in OWNER_PAGES:
        kw = {"json": {}} if method == "post" else {}
        assert getattr(anon, method)(path, **kw).status_code == 401, path
        assert getattr(client, method)(path, **kw).status_code == 403, path   # a child
        assert getattr(parent, method)(path, **kw).status_code == 403, path   # a parent
        assert "owner" in getattr(parent, method)(path, **kw).json()["detail"]
    r = upload(parent, make_pdf(TEXT))
    assert r.status_code == 403 and upload(client, make_pdf(TEXT)).status_code == 403
    assert upload(anon, make_pdf(TEXT)).status_code == 401


def test_the_owner_has_no_access_to_parent_or_child_pages(admin):
    for method, path in OTHER_PAGES:
        kw = {"json": {}} if method == "post" else {}
        assert getattr(admin, method)(path, **kw).status_code == 403, path
    me = admin.get("/api/me").json()
    assert me["role"] == "admin" and me["profile"]["email"] == ADMIN_EMAIL and "password" not in json.dumps(me)


def test_owner_login_logout_and_lockout(app, settings):
    make_admin(settings)
    c = TestClient(app)
    login = lambda email=ADMIN_EMAIL, pw=ADMIN_PASSWORD: c.post("/api/session/admin", json={"email": email, "password": pw})
    wrong, unknown = login(pw="not the password"), login(email="nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401 and wrong.json() == unknown.json()
    assert login(email=" OWNER@Example.com ").status_code == 200
    assert c.get("/api/me").json()["role"] == "admin"
    assert c.delete("/api/session").status_code == 204 and c.get("/api/me").status_code == 401
    for _ in range(5):  # a successful login clears the count, so these are five fresh failures
        login(pw="not the password")
    assert login().status_code == 429


def test_a_parents_or_childs_login_does_not_work_as_the_owner(app, parent, client, settings):
    make_admin(settings)
    c = TestClient(app)
    assert c.post("/api/session/admin", json={"email": "priya@example.com", "password": "correct horse"}).status_code == 401
    assert c.post("/api/session/parent", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}).status_code == 401


def test_the_owner_session_locks_after_20_idle_minutes(admin, settings):
    assert admin.get("/api/admin/summary").status_code == 200
    old = (datetime.now(timezone.utc) - timedelta(minutes=21)).isoformat(timespec="seconds")
    conn = sqlite3.connect(settings.db_path)
    conn.execute("UPDATE sessions SET last_seen = ? WHERE role = 'admin'", (old,))
    conn.commit()
    conn.close()
    assert admin.get("/api/admin/summary").status_code == 401


def test_summary_counts_drafts_and_library(admin):
    s = admin.get("/api/admin/summary").json()
    assert s["review"] == {"drafts": 3, "pending": 3, "approved": 0, "rejected": 0, "approved_in_bulk": 0}
    assert s["library"]["total"] == 0
    upload(admin, make_pdf(TEXT))
    admin.post("/api/admin/review/questions/g6-ss-ch05-mcq-001", json={"decision": "approve"})
    s = admin.get("/api/admin/summary").json()
    assert s["review"]["approved"] == 1 and s["library"]["total"] == 1 and s["library"]["by_kind"]["textbook"] == 1


# ---- creating the owner at the terminal ------------------------------------------------------------

def run_cli(monkeypatch, func, settings, typed, secret):
    typed, secret = iter(typed), iter(secret)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt="": next(secret))
    return func(settings)


def admin_row(settings):
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM admins").fetchall()
    conn.close()
    return rows


def test_create_admin_at_the_terminal(monkeypatch, settings, capsys, app):
    pw = "a long owner password"
    assert run_cli(monkeypatch, cli.create_admin, settings, [" Owner@Example.com ", "The Owner"], [pw, pw]) == 0
    [row] = admin_row(settings)
    assert row["email"] == "owner@example.com" and row["name"] == "The Owner"
    assert row["password_hash"].startswith("pbkdf2_sha256$") and pw not in row["password_hash"]
    assert pw not in capsys.readouterr().out
    c = TestClient(app)
    assert c.post("/api/session/admin", json={"email": "owner@example.com", "password": pw}).status_code == 200


@pytest.mark.parametrize("typed,secret,why", [
    (["nope", "Owner"], ["a long owner password", "a long owner password"], "bad email"),
    (["o@example.com", " "], ["a long owner password", "a long owner password"], "no name"),
    (["o@example.com", "Owner"], ["short", "short"], "short password"),
    (["o@example.com", "Owner"], ["a long owner password", "something different"], "mismatch"),
])
def test_create_admin_refuses_bad_input(monkeypatch, settings, app, typed, secret, why):
    assert run_cli(monkeypatch, cli.create_admin, settings, typed, secret) == 1, why
    assert admin_row(settings) == []


def test_create_admin_refuses_a_second_account_with_the_same_email(monkeypatch, settings, app):
    pw = "a long owner password"
    assert run_cli(monkeypatch, cli.create_admin, settings, ["o@example.com", "One"], [pw, pw]) == 0
    assert run_cli(monkeypatch, cli.create_admin, settings, ["O@example.com", "Two"], [pw, pw]) == 1
    assert len(admin_row(settings)) == 1


def test_reset_password_covers_the_owner(monkeypatch, settings, app, admin):
    new = "another long password"
    assert run_cli(monkeypatch, cli.reset_password, settings, ["a1"], [new, new]) == 0
    assert admin.get("/api/me").status_code == 401  # their session ended
    [row] = admin_row(settings)
    assert check_password(new, row["password_hash"]) and not check_password(ADMIN_PASSWORD, row["password_hash"])
    short = run_cli(monkeypatch, cli.reset_password, settings, ["a1"], ["short", "short"])
    assert short == 1


def test_upgrading_from_v6_keeps_reviews_and_logs_everyone_out_once(settings, mailer):
    settings.db_path.parent.mkdir(parents=True)
    conn = sqlite3.connect(settings.db_path)
    for sql in db.MIGRATIONS[:6]:
        conn.executescript(sql)
    conn.execute("PRAGMA user_version = 6")
    conn.execute("INSERT INTO parents (email, email_verified_at, password_hash, first_name, last_name, created_at)"
                 " VALUES ('p@example.com', 'x', 'h', 'P', 'Q', 'x')")
    conn.execute("INSERT INTO sessions VALUES ('tok', 'parent', 1, NULL, 'x', 'x')")
    conn.execute("INSERT INTO question_reviews (question_id, status, content_hash, parent_id, decided_at)"
                 " VALUES ('g6-ss-ch05-mcq-001', 'approved', 'h', 1, 'x')")
    conn.commit()
    conn.close()
    create_app(settings, mailer=mailer)
    conn = sqlite3.connect(settings.db_path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == len(db.MIGRATIONS)
    assert conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0
    assert conn.execute("SELECT status, admin_id FROM question_reviews").fetchall() == [("approved", None)]
    assert conn.execute("SELECT COUNT(*) FROM admins").fetchone()[0] == 0
    conn.close()
    assert list(settings.db_path.parent.glob("owlmate.db.before-v7-*.bak"))


# ---- the content library -------------------------------------------------------------------------

def test_a_pdf_is_stored_read_and_listed(admin, settings):
    pdf = make_pdf(TEXT)
    r = upload(admin, pdf, name="Science Grade 6 Ch4.pdf", title="Magnets chapter", subject="science", grade="6", chapter_no="4", notes="from school")
    assert r.status_code == 201, r.text
    item = r.json()
    assert (item["status"], item["pages"], item["kind"], item["subject"], item["grade"], item["chapter_no"]) == (
        "text_ready", 1, "textbook", "science", 6, 4)
    assert item["text_chars"] >= 40 and item["title"] == "Magnets chapter" and item["file_name"] == "Science Grade 6 Ch4.pdf"
    stored = list(settings.library_dir.rglob("*.pdf"))
    assert len(stored) == 1 and stored[0].read_bytes() == pdf
    assert "sound travels" in next(settings.library_dir.rglob("*.extracted.txt")).read_text().lower()
    assert [i["id"] for i in admin.get("/api/admin/library").json()] == [item["id"]]
    dl = admin.get(f"/api/admin/library/{item['id']}/file")
    assert dl.status_code == 200 and dl.content == pdf and "attachment" in dl.headers["content-disposition"]
    assert "stored_as" not in json.dumps(item) and str(settings.library_dir) not in json.dumps(item)


def test_a_scanned_pdf_or_picture_is_marked_as_needing_ocr(admin):
    assert upload(admin, blank_pdf(), name="scan.pdf").json()["status"] == "needs_ocr"
    for content, name in [(PNG, "page.png"), (JPG, "photo.jpg")]:
        r = upload(admin, content, name=name, kind="worksheet")
        assert r.status_code == 201 and r.json()["status"] == "needs_ocr"


def test_plain_text_is_accepted(admin):
    r = upload(admin, "Chapter notes: magnets have two poles.".encode(), name="notes.txt", kind="notes")
    assert r.status_code == 201 and r.json()["status"] == "text_ready" and r.json()["text_chars"] > 10


def test_what_a_file_really_is_matters_not_its_name(admin, settings):
    for content, name in [
        (b"<html><script>alert(1)</script></html>\x00binary", "evil.pdf"),
        (b"MZ\x90\x00\x03\x00\x00\x00", "program.png"),
        (b"\x00\x01\x02 binary", "data.txt"),
        (b"PK\x03\x04\x14\x00\x00\x00\x08\x00 zip data", "archive.pdf"),
    ]:
        r = upload(admin, content, name=name)
        assert r.status_code == 422 and "file" in r.json()["detail"]["fields"], name
    assert upload(admin, b"", name="empty.pdf").status_code == 422
    assert not list(settings.library_dir.rglob("*.pdf")) and not list(settings.library_dir.glob(".incoming-*"))


def test_filenames_cannot_escape_the_library(admin, settings, tmp_path):
    r = upload(admin, make_pdf(TEXT), name="../../../outside/evil name<>.pdf")
    assert r.status_code == 201
    assert "/" not in r.json()["file_name"] and ".." not in r.json()["file_name"] and "<" not in r.json()["file_name"]
    inside = {p.resolve() for p in settings.library_dir.rglob("*") if p.is_file()}
    assert inside and all(settings.library_dir.resolve() in p.parents for p in inside)
    assert not (tmp_path.parent / "outside").exists()


def test_the_same_file_is_not_stored_twice(admin):
    pdf = make_pdf(TEXT)
    assert upload(admin, pdf, title="First").status_code == 201
    r = upload(admin, pdf, name="renamed.pdf", title="Second")
    assert r.status_code == 409 and "First" in r.json()["detail"]["message"]
    assert len(admin.get("/api/admin/library").json()) == 1


def test_files_over_the_size_limit_are_refused(app, settings, mailer):
    small = TestClient(create_app(replace(settings, max_upload_bytes=200), mailer=mailer))
    make_admin(settings)
    small.post("/api/session/admin", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    r = upload(small, make_pdf(TEXT * 20))
    assert r.status_code == 413 and "too big" in r.json()["detail"]
    assert not list(settings.library_dir.glob(".incoming-*"))


def test_upload_form_errors_are_per_field(admin):
    r = upload(admin, make_pdf(TEXT), kind="magazine", grade="13", subject="cookery", chapter_no="0")
    assert r.status_code == 422
    assert set(r.json()["detail"]["fields"]) == {"kind", "grade", "subject", "chapter_no"}
    assert upload(admin, make_pdf(TEXT), kind="link").status_code == 422  # links have their own endpoint
    # no title given: the file name is used
    ok = upload(admin, make_pdf(TEXT + " extra"), name="My worksheet.pdf", kind="worksheet")
    assert ok.json()["title"] == "My worksheet"


def test_links_are_saved_not_fetched_and_only_web_addresses_are_allowed(admin):
    ok = admin.post("/api/admin/library/links", json={
        "title": "NCERT books", "url": "https://ncert.nic.in/textbook.php", "subject": "maths", "grade": 6, "notes": "official"})
    assert ok.status_code == 201 and ok.json()["status"] == "link_saved" and ok.json()["kind"] == "link"
    assert admin.post("/api/admin/library/links", json={"title": "Again", "url": "https://ncert.nic.in/textbook.php"}).status_code == 409
    for bad in ["javascript:alert(1)", "file:///etc/passwd", "ftp://example.com/x", "example.com/x",
                "https://user:pass@example.com/", "https://exa mple.com/", "data:text/html,hi"]:
        r = admin.post("/api/admin/library/links", json={"title": "x", "url": bad})
        assert r.status_code == 422 and "url" in r.json()["detail"]["fields"], bad
    assert len(admin.get("/api/admin/library").json()) == 1


def test_deleting_removes_the_record_and_the_files(admin, settings):
    item = upload(admin, make_pdf(TEXT)).json()
    assert admin.delete(f"/api/admin/library/{item['id']}").status_code == 204
    assert admin.get("/api/admin/library").json() == []
    assert not [p for p in settings.library_dir.rglob("*") if p.is_file()]
    assert admin.delete(f"/api/admin/library/{item['id']}").status_code == 404
    assert admin.get(f"/api/admin/library/{item['id']}/file").status_code == 404
    link = admin.post("/api/admin/library/links", json={"title": "L", "url": "https://example.com/"}).json()
    assert admin.delete(f"/api/admin/library/{link['id']}").status_code == 204
    assert upload(admin, make_pdf(TEXT)).status_code == 201  # and the same file can be added again


def test_responses_forbid_guessing_file_types(admin):
    assert admin.get("/api/admin/library").headers["x-content-type-options"] == "nosniff"
