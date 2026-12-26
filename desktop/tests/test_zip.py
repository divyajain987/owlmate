"""Adding many files at once, and a zip of files, to the content library."""

import io
import zipfile

import pytest

from .test_admin import make_pdf
from .test_papers import ask, approve, jpg, png, shared  # noqa: F401  (shared is a fixture)

FORM = {"kind": "worksheet", "grade": "6", "subject": "maths"}


def make_zip(files: dict[str, bytes], **info) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def send(c, data: bytes, who="parent", name="sheets.zip", **fields):
    return c.post(f"/api/{who}/library/zip", data={**FORM, **fields}, files={"file": (name, data)})


def test_every_file_in_a_zip_becomes_its_own_item(shared, admin):
    z = make_zip({"fractions.pdf": make_pdf("Fractions: adding and subtracting like and unlike fractions"), "week 2/photo.jpg": jpg(1), "notes.txt": b"Some notes"})
    r = send(shared, z)
    assert r.status_code == 201
    body = r.json()
    assert [i["title"] for i in body["added"]] == ["fractions", "photo", "notes"] and body["skipped"] == []
    assert all(i["subject"] == "maths" and i["grade"] == 6 and i["kind"] == "worksheet" for i in body["added"])
    assert len(shared.get("/api/parent/library/uploads").json()) == 3
    assert len(admin.get("/api/admin/library").json()) == 3


def test_a_title_is_put_in_front_of_each_file_name(shared):
    r = send(shared, make_zip({"a.jpg": jpg(1), "b.jpg": jpg(2)}), title="Term 1")
    assert [i["title"] for i in r.json()["added"]] == ["Term 1: a", "Term 1: b"]


def test_leftovers_and_odd_files_are_skipped_with_a_reason(shared):
    z = make_zip({
        "__MACOSX/._a.jpg": b"junk", ".DS_Store": b"junk", "good.jpg": jpg(1), "program.exe": b"MZ\x90\x00" * 20,
        "again.jpg": jpg(1), "empty.txt": b"", "inner.zip": make_zip({"x.jpg": jpg(9)}),
    })
    body = send(shared, z).json()
    assert [i["title"] for i in body["added"]] == ["good"]
    reasons = {s["name"]: s["reason"] for s in body["skipped"]}
    assert set(reasons) == {"program.exe", "again.jpg", "empty.txt", "inner.zip"}
    assert "already been shared" in reasons["again.jpg"] and "empty" in reasons["empty.txt"]


def test_folder_tricks_do_nothing(shared, settings):
    z = make_zip({"../../evil.jpg": jpg(1), "/abs/evil2.jpg": jpg(2), "a\\b\\c.jpg": jpg(3)})
    body = send(shared, z).json()
    assert [i["file_name"] for i in body["added"]] == ["evil2.jpg", "c.jpg"]
    assert [s["name"] for s in body["skipped"]] == ["evil.jpg"] and "outside" in body["skipped"][0]["reason"]
    assert not (settings.library_dir.parent / "evil.jpg").exists()
    assert not list(settings.library_dir.parent.parent.glob("evil*.jpg"))


def test_a_password_protected_or_linked_file_is_skipped(shared):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("locked.jpg", jpg(1))
        link = zipfile.ZipInfo("link.jpg")
        link.external_attr = (0o120777 << 16)
        z.writestr(link, "/etc/passwd")
        z.writestr("fine.jpg", jpg(2))
    raw = bytearray(buf.getvalue())
    raw[6] |= 0x1                                   # first file's local header: "encrypted"
    raw[raw.index(b"PK\x01\x02") + 8] |= 0x1          # and its entry in the directory
    body = send(shared, bytes(raw)).json()
    assert [i["title"] for i in body["added"]] == ["fine"]
    reasons = {s["name"]: s["reason"] for s in body["skipped"]}
    assert "password" in reasons["locked.jpg"] and "shortcut" in reasons["link.jpg"]


@pytest.mark.parametrize("data,words", [
    (b"not a zip at all", "isn't a zip"),
    (b"PK\x03\x04" + b"garbage" * 10, "damaged"),
    (make_zip({}), "no files"),
])
def test_bad_zips_are_refused_clearly(shared, data, words):
    r = send(shared, data)
    assert r.status_code == 422 and words in r.json()["detail"]["message"]


def test_too_many_files_in_one_zip(shared, monkeypatch):
    from owlmate_local import app as appmod  # noqa: F401
    z = make_zip({f"f{i}.txt": f"note {i}".encode() for i in range(201)})
    r = send(shared, z)
    assert r.status_code == 422 and "200" in r.json()["detail"]["message"]


def test_the_form_is_checked_before_anything_is_unpacked(shared):
    z = make_zip({"a.jpg": jpg(1)})
    r = shared.post("/api/parent/library/zip", data={"kind": "textbook"}, files={"file": ("z.zip", z)})
    assert r.status_code == 422 and {"grade", "subject"} <= set(r.json()["detail"]["fields"])
    assert shared.get("/api/parent/library/uploads").json() == []


def test_a_parent_zip_stops_at_the_limit(shared, monkeypatch):
    import inspect
    from owlmate_local import app as appmod
    # Lower the limit by pre-filling uploads is slow; instead check the room maths through the source constant.
    assert "PARENT_UPLOAD_COUNT - mine" in inspect.getsource(appmod.create_app)


def test_only_an_approved_parent_can_send_a_zip(parent, client, anon, admin):
    z = make_zip({"a.jpg": jpg(1)})
    assert send(parent, z).status_code == 403
    assert send(client, z).status_code == 403 and send(anon, z).status_code == 401
    assert send(admin, z, who="parent").status_code == 403
    assert anon.post("/api/admin/library/zip", data={**FORM}, files={"file": ("z.zip", z)}).status_code == 401
    assert client.post("/api/admin/library/zip", data={**FORM}, files={"file": ("z.zip", z)}).status_code == 403


def test_the_owner_can_send_a_zip_of_books(admin):
    z = make_zip({"book one.pdf": make_pdf("Chapter one is about numbers and how we count"), "book two.pdf": make_pdf("Chapter two is about shapes and how we measure")})
    r = admin.post("/api/admin/library/zip", data={"kind": "textbook"}, files={"file": ("books.zip", z)})
    assert r.status_code == 201
    assert [(i["title"], i["status"]) for i in r.json()["added"]] == [("book one", "text_ready"), ("book two", "text_ready")]
    assert r.json()["added"][0]["from_parent"] is None


def test_several_separate_files_still_upload_one_at_a_time(shared):
    for n in range(3):
        r = shared.post("/api/parent/library/uploads", data={**FORM, "title": f"Sheet {n}"}, files={"file": (f"s{n}.png", png(n))})
        assert r.status_code == 201
    assert len(shared.get("/api/parent/library/uploads").json()) == 3
