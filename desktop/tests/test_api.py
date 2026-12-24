import sqlite3

CH = "g6-social-science-ch01"


def play(client, round_, choices):
    for question in round_["questions"]:
        r = client.post(
            f"/api/rounds/{round_['round_id']}/answers",
            json={"question_id": question["id"], "chosen": choices[question["id"]]},
        )
        assert r.status_code == 200, r.text
    return client.post(f"/api/rounds/{round_['round_id']}/finish").json()


def test_pages_are_served(anon):
    client = anon
    assert "OwlMate" in client.get("/").text
    assert client.get("/static/app.js").status_code == 200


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
    ids = [x["id"] for x in r["questions"]]
    # Right on mcq-001 and tf-001; wrong on mcq-002 and mcq-003.
    choices = dict(zip(ids, ["A", "A", "A", "B"]))
    res = play(client, r, choices)
    assert (res["correct"], res["total"], res["percent"], res["to_retry"]) == (2, 4, 50, 2)
    wrong = [i for i in res["items"] if not i["is_correct"]]
    assert {i["id"] for i in wrong} == {ids[1], ids[2]}
    assert all(i["explanation"] for i in res["items"])

    retry = client.post("/api/rounds", json={"kind": "retry_wrong", "from_round_id": r["round_id"]}).json()
    assert [x["id"] for x in retry["questions"]] == [ids[1], ids[2]]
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
    ids = [x["id"] for x in r["questions"]]
    play(client, r, dict(zip(ids, ["A", "C", "A", "A"])))  # Topic Two: both wrong
    [ch] = client.get("/api/progress").json()["chapters"]
    assert ch["weak_sub_topics"] == [{"sub_topic": "Topic Two", "right": 0, "seen": 2}]


def test_answer_rules(client):
    r = client.post("/api/rounds", json={"chapter_key": CH}).json()
    rid, qid = r["round_id"], r["questions"][0]["id"]
    url = f"/api/rounds/{rid}/answers"
    assert client.post(url, json={"question_id": qid, "chosen": "Z"}).status_code == 422
    assert client.post(url, json={"question_id": "g6-ss-ch99-mcq-001", "chosen": "A"}).status_code == 404
    assert client.post(url, json={"question_id": qid, "chosen": "A"}).status_code == 200
    assert client.post(url, json={"question_id": qid, "chosen": "B"}).status_code == 409
    finished = client.post(f"/api/rounds/{rid}/finish").json()
    assert finished["answered"] == 1 and finished["to_retry"] == 3  # skipped ones count for retry
    assert client.post(url, json={"question_id": r["questions"][1]["id"], "chosen": "A"}).status_code == 409


def test_unknown_chapter_and_round(client):
    assert client.post("/api/rounds", json={"chapter_key": "nope"}).status_code == 404
    assert client.get("/api/rounds/999").status_code == 404


def test_backup_is_a_working_copy(parent, client, settings):
    r = client.post("/api/rounds", json={"chapter_key": CH}).json()
    client.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": r["questions"][0]["id"], "chosen": "A"})
    made = parent.post("/api/parent/backups").json()
    assert parent.get("/api/parent/backups").json()[0]["name"] == made["name"]
    dl = parent.get(f"/api/parent/backups/{made['name']}")
    assert dl.status_code == 200
    copy = sqlite3.connect(settings.backup_dir / made["name"])
    assert copy.execute("SELECT COUNT(*) FROM answers").fetchone()[0] == 1
    copy.close()
    assert parent.get("/api/parent/backups/..%2Fowlmate.db").status_code == 404
    assert parent.get("/api/parent/backups/owlmate.db").status_code == 404


def test_progress_survives_restart(settings, client, mailer):
    from fastapi.testclient import TestClient

    from owlmate_local.app import create_app

    r = client.post("/api/rounds", json={"chapter_key": CH}).json()
    client.post(f"/api/rounds/{r['round_id']}/finish")
    fresh = TestClient(create_app(settings, mailer=mailer))
    assert fresh.post("/api/session/child", json={"username": "aarav", "password": "secret1"}).status_code == 200
    assert fresh.get("/api/progress").json()["chapters"][0]["rounds"] == 1
