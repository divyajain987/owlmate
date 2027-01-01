"""Feedback about the app: a parent or a child sends it, the owner reads it and can reply."""

from fastapi.testclient import TestClient

from .conftest import sign_up


def send(c, **over):
    body = {"kind": "idea", "text": "Please add a timer to the practice screen.", "page": "/practice/", "device": "iPad Safari", **over}
    return c.post("/api/feedback", json=body)


def test_a_parent_and_a_child_can_send_feedback_and_see_their_own(parent, client):
    assert send(parent).status_code == 201
    assert send(client, kind="problem", text="The Hindi question had no passage.").status_code == 201
    mine_parent = parent.get("/api/feedback").json()
    mine_child = client.get("/api/feedback").json()
    assert [f["kind"] for f in mine_parent] == ["idea"] and [f["kind"] for f in mine_child] == ["problem"]  # each sees only their own
    assert mine_parent[0]["status"] == "new" and mine_parent[0]["reply"] is None


def test_bad_feedback_is_refused(parent, anon):
    assert send(parent, text="no").status_code == 422
    assert send(parent, kind="rude").status_code == 422
    assert send(parent, text="x" * 2001).status_code == 422
    assert send(anon).status_code == 401


def test_there_is_a_daily_limit(parent):
    for n in range(20):
        assert send(parent, text=f"Feedback number {n}, thanks.").status_code == 201
    assert send(parent, text="One more than is allowed.").status_code == 429


def test_the_owner_reads_feedback_with_who_sent_it_and_can_reply(parent, client, admin):
    send(parent, kind="problem", text="The PDF did not download on my phone.")
    send(client, text="Can we have a dark mode?")
    got = admin.get("/api/admin/feedback").json()
    assert got["counts"] == {"new": 2, "seen": 0, "done": 0} and len(got["items"]) == 2
    by_kind = {i["kind"]: i for i in got["items"]}
    assert by_kind["problem"]["parent_name"] and by_kind["problem"]["parent_email"] and by_kind["problem"]["child"] is None
    assert by_kind["idea"]["child"]["grade"] == 6 and by_kind["idea"]["page"] == "/practice/" and by_kind["idea"]["device"] == "iPad Safari"
    fid = by_kind["problem"]["id"]
    done = admin.patch(f"/api/admin/feedback/{fid}", json={"owner_note": "Fixed in the next update, thank you."}).json()
    assert done["status"] == "seen" and done["reply"] == "Fixed in the next update, thank you."  # a reply means it has been read
    assert admin.patch(f"/api/admin/feedback/{fid}", json={"status": "done"}).json()["status"] == "done"
    assert admin.get("/api/admin/feedback?status=done").json()["items"][0]["id"] == fid
    assert parent.get("/api/feedback").json()[0]["reply"] == "Fixed in the next update, thank you."  # the sender sees the reply
    assert admin.get("/api/admin/summary").json()["feedback"] == {"new": 1}
    assert admin.patch("/api/admin/feedback/999", json={"status": "done"}).status_code == 404
    assert admin.get("/api/admin/feedback?status=nope").status_code == 422


def test_only_the_owner_reads_all_feedback(parent, client, admin, app, mailer):
    send(parent)
    assert parent.get("/api/admin/feedback").status_code == 403
    assert client.get("/api/admin/feedback").status_code == 403
    assert admin.get("/api/feedback").status_code == 403  # the owner has no feedback of their own to send
    other = TestClient(app)
    sign_up(other, mailer, email="other@example.com")
    assert other.get("/api/feedback").json() == []  # another family does not see it
