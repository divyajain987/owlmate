import sqlite3

from fastapi.testclient import TestClient

from owlmate_local.app import create_app

CH = "g6-social-science-ch01"


def play(client, round_, choices):
    for question in round_["questions"]:
        r = client.post(
            f"/api/rounds/{round_['round_id']}/answers",
            json={"question_id": question["id"], "chosen": choices[question["id"]]},
        )
        assert r.status_code == 200, r.text
    return client.post(f"/api/rounds/{round_['round_id']}/finish").json()


def test_without_a_build_the_home_page_says_how_to_build_it(anon):
    r = anon.get("/")
    assert r.status_code == 503 and "npm run build" in r.text
    assert anon.get("/api/health").status_code == 200  # the API doesn't need the screens


def test_the_built_screens_are_served_and_the_api_still_wins(settings, mailer, tmp_path):
    from dataclasses import replace

    ui = tmp_path / "ui"
    (ui / "login").mkdir(parents=True)
    (ui / "index.html").write_text("<title>OwlMate home</title>")
    (ui / "login" / "index.html").write_text("<title>OwlMate login</title>")
    (ui / "404.html").write_text("<title>Not found page</title>")
    (ui / "_next").mkdir()
    (ui / "_next" / "app.js").write_text("console.log(1)")
    c = TestClient(create_app(replace(settings, ui_dir=ui), mailer=mailer))
    assert "OwlMate home" in c.get("/").text
    assert "OwlMate login" in c.get("/login/").text
    assert c.get("/login", follow_redirects=False).status_code in (307, 308)  # to /login/
    assert c.get("/_next/app.js").status_code == 200
    missing = c.get("/nothing-here/")
    assert missing.status_code == 404 and "Not found page" in missing.text
    assert c.get("/api/health").json()["ok"] is True
    assert c.get("/api/me").status_code == 401  # real API answers, not a page


def test_chapters_list(client):
    [ch] = client.get("/api/chapters").json()
    assert ch["key"] == CH and ch["practice_count"] == 4 and ch["later_count"] == 1


def test_round_hides_answers_until_answered(client):
    r = client.post("/api/rounds", json={"chapter_key": CH}).json()
    assert len(r["questions"]) == 4
    for question in r["questions"]:
        assert "correct_answer" not in question and "explanation" not in question


def test_full_round_results_and_retry_wrong(client):
    r = client.post("/api/rounds", json={"chapter_key": CH}).json()
    ids = sorted(x["id"] for x in r["questions"])  # the order shown is random
    # Right on mcq-001 and tf-001; wrong on mcq-002 and mcq-003.
    choices = dict(zip(ids, ["A", "A", "A", "B"]))
    res = play(client, r, choices)
    assert (res["correct"], res["total"], res["percent"], res["to_retry"]) == (2, 4, 50, 2)
    wrong = [i for i in res["items"] if not i["is_correct"]]
    assert {i["id"] for i in wrong} == {ids[1], ids[2]}
    assert all(i["explanation"] for i in res["items"])

    retry = client.post("/api/rounds", json={"kind": "retry_wrong", "from_round_id": r["round_id"]}).json()
    assert sorted(x["id"] for x in retry["questions"]) == [ids[1], ids[2]]
    res2 = play(client, retry, {ids[1]: "C", ids[2]: "B"})
    assert res2["percent"] == 100 and res2["to_retry"] == 0

    again = client.post("/api/rounds", json={"kind": "retry_wrong", "from_round_id": retry["round_id"]})
    assert again.status_code == 409

    progress = client.get("/api/progress").json()
    [ch] = progress["chapters"]
    assert ch["rounds"] == 2
    assert ch["best_percent"] == 50  # only whole-chapter rounds count for best/latest
    assert ch["mastered"] == 4
    assert ch["weak_sub_topics"] == []
    assert progress["answers"] == 6 and progress["days_practised"] == 1


def test_weak_sub_topics(client):
    r = client.post("/api/rounds", json={"chapter_key": CH}).json()
    ids = sorted(x["id"] for x in r["questions"])  # the order shown is random
    play(client, r, dict(zip(ids, ["A", "C", "A", "A"])))  # Topic Two: both wrong
    [ch] = client.get("/api/progress").json()["chapters"]
    assert ch["weak_sub_topics"] == [{"sub_topic": "Topic Two", "right": 0, "seen": 2}]


def test_answer_rules(client):
    r = client.post("/api/rounds", json={"chapter_key": CH}).json()
    ids = sorted(x["id"] for x in r["questions"])  # the order shown is random; mcq-001's answer is A
    rid, qid = r["round_id"], ids[0]
    url = f"/api/rounds/{rid}/answers"
    assert client.post(url, json={"question_id": qid, "chosen": "Z"}).status_code == 422
    assert client.post(url, json={"question_id": "g6-ss-ch99-mcq-001", "chosen": "A"}).status_code == 404
    assert client.post(url, json={"question_id": qid, "chosen": "A"}).status_code == 200
    assert client.post(url, json={"question_id": qid, "chosen": "B"}).status_code == 409
    finished = client.post(f"/api/rounds/{rid}/finish").json()
    assert finished["answered"] == 1 and finished["to_retry"] == 3  # skipped ones count for retry
    assert client.post(url, json={"question_id": ids[1], "chosen": "A"}).status_code == 409


def test_unknown_chapter_and_round(client):
    assert client.post("/api/rounds", json={"chapter_key": "nope"}).status_code == 404
    assert client.get("/api/rounds/999").status_code == 404


def test_backup_is_a_working_copy(admin, client, settings):
    r = client.post("/api/rounds", json={"chapter_key": CH}).json()
    client.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": r["questions"][0]["id"], "chosen": "A"})
    made = admin.post("/api/admin/backups").json()
    assert admin.get("/api/admin/backups").json()[0]["name"] == made["name"]
    dl = admin.get(f"/api/admin/backups/{made['name']}")
    assert dl.status_code == 200
    copy = sqlite3.connect(settings.backup_dir / made["name"])
    assert copy.execute("SELECT COUNT(*) FROM answers").fetchone()[0] == 1
    copy.close()
    assert admin.get("/api/admin/backups/..%2Fowlmate.db").status_code == 404
    assert admin.get("/api/admin/backups/owlmate.db").status_code == 404


def test_backups_are_the_owners_alone_because_they_hold_every_familys_accounts(parent, client, anon, admin):
    for method, path in [("get", "/api/admin/backups"), ("post", "/api/admin/backups"), ("get", "/api/admin/backups/owlmate-x.db")]:
        assert getattr(anon, method)(path).status_code == 401, path
        assert getattr(client, method)(path).status_code == 403, path   # a child
        assert getattr(parent, method)(path).status_code == 403, path   # a parent
    made = admin.post("/api/admin/backups").json()
    assert parent.get(f"/api/admin/backups/{made['name']}").status_code == 403
    for method, path in [("get", "/api/parent/backups"), ("post", "/api/parent/backups")]:  # the old addresses are gone
        assert getattr(parent, method)(path).status_code in (404, 405), path


def test_progress_survives_restart(settings, client, mailer):
    from fastapi.testclient import TestClient

    from owlmate_local.app import create_app

    r = client.post("/api/rounds", json={"chapter_key": CH}).json()
    client.post(f"/api/rounds/{r['round_id']}/finish")
    fresh = TestClient(create_app(settings, mailer=mailer))
    assert fresh.post("/api/session/child", json={"username": "aarav", "password": "secret1"}).status_code == 200
    assert fresh.get("/api/progress").json()["chapters"][0]["rounds"] == 1


def test_progress_has_what_the_charts_need(client):
    r = client.post("/api/rounds", json={"chapter_key": CH}).json()
    ids = sorted(q["id"] for q in r["questions"])  # the order shown is random
    for qid, choice in zip(ids, ["A", "A", "A", "B"]):  # Topic One: right, wrong; Topic Two: wrong, right
        client.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": qid, "chosen": choice})
    client.post(f"/api/rounds/{r['round_id']}/finish")
    p = client.get("/api/progress").json()

    [ch] = p["chapters"]
    assert ch["topics"] == [
        {"sub_topic": "Topic One", "total": 2, "seen": 2, "right": 1},
        {"sub_topic": "Topic Two", "total": 2, "seen": 2, "right": 1},
    ]
    [h] = p["history"]
    assert (h["round_id"], h["percent"], h["correct"], h["total"], h["kind"]) == (r["round_id"], 50, 2, 4, "chapter")
    assert h["chapter_title"] == "Test Chapter" and h["finished_at"]

    assert len(p["activity"]) == 28
    assert p["activity"][-1]["answers"] == 4 and sum(d["answers"] for d in p["activity"]) == 4
    assert [d["date"] for d in p["activity"]] == sorted(d["date"] for d in p["activity"])


def test_an_unplayed_chapter_still_lists_its_topics(client):
    [ch] = client.get("/api/progress").json()["chapters"]
    assert all(t["seen"] == 0 and t["right"] == 0 for t in ch["topics"]) and len(ch["topics"]) == 2
    assert client.get("/api/progress").json()["history"] == []


def test_a_round_in_progress_does_not_reveal_answers_not_yet_given(client, parent):
    r = client.post("/api/rounds", json={"chapter_key": CH}).json()
    first = r["questions"][0]["id"]
    client.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": first, "chosen": "A"})

    mid = client.get(f"/api/rounds/{r['round_id']}").json()
    done = [i for i in mid["items"] if i["chosen"] is not None]
    todo = [i for i in mid["items"] if i["chosen"] is None]
    assert len(done) == 1 and done[0]["correct_answer"] and done[0]["explanation"]
    assert len(todo) == 3 and all(i["correct_answer"] is None and i["explanation"] is None for i in todo)

    client.post(f"/api/rounds/{r['round_id']}/finish")  # once finished, the whole review is shown
    end = client.get(f"/api/rounds/{r['round_id']}").json()
    assert all(i["correct_answer"] and i["explanation"] for i in end["items"])

    [kid] = parent.get("/api/parent/children").json()  # a parent always sees everything
    assert all(i["correct_answer"] for i in parent.get(f"/api/parent/children/{kid['id']}/rounds/{r['round_id']}").json()["items"])
