"""Rewards: stars for test scores, streak and badge bonuses, accepted reports, levels, and treats a parent sets."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from owlmate_local import rewards

from .conftest import CHILD_PASSWORD, add_child, sign_up
from .test_api import CH


def test_a_new_student_starts_with_nothing(client):
    s = client.get("/api/rewards").json()
    assert (s["balance"], s["available"], s["lifetime"]) == (0, 0, 0)
    assert s["level"]["name"] == "Egg" and s["streak"] == {"current": 0, "best": 0, "practised_today": False, "start": ""}
    assert len(s["badges"]) == len(rewards.BADGES) and all(b["earned_at"] is None for b in s["badges"])
    assert s["treats"] == [] and s["how"]["cap"] == rewards.DAILY_CAP
    assert s["how"]["tiers"] == [{"percent": 85, "stars": 1}, {"percent": 95, "stars": 2}, {"percent": 100, "stars": 3}]


def test_the_star_tiers():
    assert [rewards.stars_for(p) for p in (0, 50, 84.9, 85, 90, 94.9, 95, 99.9, 100)] == [0, 0, 0, 1, 1, 1, 2, 2, 3]


def test_a_single_answer_earns_no_stars(client):
    r = client.post("/api/rounds", json={"chapter_key": CH}).json()
    got = client.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": r["questions"][0]["id"], "chosen": "A"}).json()
    assert got["rewards"]["points"] == 0
    s = client.get("/api/rewards").json()
    assert s["balance"] == 0 and s["streak"]["practised_today"] is True  # but it counts as a practice day


def test_a_round_with_fewer_than_five_questions_is_practice_not_a_test(client):
    res = score(client, 4, 4)  # all four right, but too few questions to count as a test
    assert res["counted"] is False and res["why"] == "short" and res["stars"] == 0
    assert client.get("/api/rewards").json()["balance"] == rewards.BADGE_BONUS  # only the "first round" badge


# a bigger bank for the score tests: ten questions, so every percentage is easy to hit
@pytest.fixture
def data_dir(tmp_path):
    import json
    import shutil

    from .conftest import SCHEMA

    d = tmp_path / "data"
    (d / "grade6" / "social-science").mkdir(parents=True)
    (d / "schemas").mkdir()
    shutil.copy(SCHEMA, d / "schemas" / "question.schema.json")
    qs = [
        {"id": f"g6-ss-ch01-mcq-{n:03d}", "grade": 6, "subject": "social-science", "chapter_no": 1, "chapter_title": "Rivers",
         "sub_topic": "Rivers", "type": "mcq", "difficulty": "easy", "bloom_level": "remember", "stem": f"Question {n}?",
         "options": [{"key": k, "text": f"Option {k}"} for k in "ABCD"], "correct_answer": "A",
         "explanation": "Because option A is the right one.", "marks": 1}
        for n in range(1, 21)
    ]
    (d / "grade6" / "social-science" / "ch01.json").write_text(json.dumps({"meta": {"total_questions": len(qs)}, "questions": qs}))
    return d


def badges_earned(client):
    return [b["id"] for b in client.get("/api/rewards").json()["badges"] if b["earned_at"]]


def score(client, n_right, count, **body):
    """A test of `count` questions with `n_right` answered right (the right answer is always A)."""
    r = client.post("/api/rounds", json={"chapter_key": CH, "count": count, **body}).json()
    for i, q in enumerate(r["questions"]):
        client.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": q["id"], "chosen": "A" if i < n_right else "D"})
    return client.post(f"/api/rounds/{r['round_id']}/finish").json()["rewards"]


def test_85_percent_earns_a_star_95_two_and_100_three(client):
    assert score(client, 8, 10)["stars"] == 0        # 80%: not yet
    assert score(client, 17, 20)["stars"] == 1       # 85%
    assert score(client, 9, 10)["stars"] == 1        # 90%
    assert score(client, 19, 20)["stars"] == 2       # 95%
    assert score(client, 10, 10)["stars"] == 3       # 100%
    s = client.get("/api/rewards").json()
    assert s["balance"] == (1 + 1 + 2 + 3) + 5 * len(badges_earned(client))  # the stars, plus 5 for each badge
    assert [e["detail"] for e in s["recent"] if e["kind"] == "test"][:2] == ["scored 100%", "scored 95%"]


def test_unanswered_questions_count_against_the_score(client):
    r = client.post("/api/rounds", json={"chapter_key": CH, "count": 10}).json()
    for q in r["questions"][:8]:  # eight right, two skipped: 80%
        client.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": q["id"], "chosen": "A"})
    res = client.post(f"/api/rounds/{r['round_id']}/finish").json()["rewards"]
    assert res["percent"] == 80 and res["stars"] == 0


def test_a_round_is_scored_once(client):
    r = client.post("/api/rounds", json={"chapter_key": CH, "count": 10}).json()
    for q in r["questions"]:
        client.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": q["id"], "chosen": "A"})
    assert client.post(f"/api/rounds/{r['round_id']}/finish").json()["rewards"]["stars"] == 3
    assert client.post(f"/api/rounds/{r['round_id']}/finish").json()["rewards"] is None
    assert client.get("/api/rewards").json()["balance"] == 3 + 5 * len(badges_earned(client))


def test_retrying_mistakes_earns_no_stars(client):
    first = client.post("/api/rounds", json={"chapter_key": CH, "count": 10}).json()
    for q in first["questions"]:
        client.post(f"/api/rounds/{first['round_id']}/answers", json={"question_id": q["id"], "chosen": "D"})
    client.post(f"/api/rounds/{first['round_id']}/finish")
    retry = client.post("/api/rounds", json={"kind": "retry_wrong", "from_round_id": first["round_id"]}).json()
    for q in retry["questions"]:
        client.post(f"/api/rounds/{retry['round_id']}/answers", json={"question_id": q["id"], "chosen": "A"})
    res = client.post(f"/api/rounds/{retry['round_id']}/finish").json()["rewards"]
    assert res["counted"] is False and res["why"] == "retry" and res["stars"] == 0


def test_stars_from_tests_have_a_daily_cap(app, client):
    app.state.today = lambda: date(2026, 12, 20)
    got = [score(client, 10, 10)["stars"] for _ in range(5)]  # five perfect tests: 3 stars each, but only 12 a day
    assert got == [3, 3, 3, 3, 0]
    s = client.get("/api/rewards").json()
    assert s["balance"] == 12 + 5 * len(badges_earned(client)) and s["today"] == {"stars": 12, "cap": 12}  # badges are outside the cap
    app.state.today = lambda: date(2026, 12, 21)
    assert score(client, 10, 10)["stars"] == 3  # a new day


def test_each_new_badge_earns_five_stars(client):
    res = score(client, 10, 10)
    assert {b["id"] for b in res["badges"]} == {"first_round", "star_test"}  # "answers_10" came with the tenth answer
    assert res["stars"] == 3 and res["points"] == 3 + rewards.BADGE_BONUS * 2
    earned = badges_earned(client)
    assert {"first_round", "answers_10", "star_test"} <= set(earned)
    assert client.get("/api/rewards").json()["balance"] == 3 + 5 * len(earned)
    again = score(client, 10, 10)  # badges are paid once
    assert not again["badges"] and again["points"] == again["stars"]


def test_a_streak_counts_days_in_a_row_and_pays_a_bonus(app, client):
    for i in range(3):
        d = date(2026, 12, 20) + timedelta(days=i)
        app.state.today = lambda d=d: d
        r = client.post("/api/rounds", json={"chapter_key": CH, "count": 1}).json()
        client.post(f"/api/rounds/{r['round_id']}/answers", json={"question_id": r["questions"][0]["id"], "chosen": "A"})
    s = client.get("/api/rewards").json()
    assert s["streak"]["current"] == 3 and s["streak"]["best"] == 3
    assert next(b for b in s["badges"] if b["id"] == "streak_3")["earned_at"]
    assert s["balance"] == rewards.STREAK_BONUS[3] + rewards.BADGE_BONUS  # 3 days in a row: +5, and the badge: +5
    assert [e["kind"] for e in s["recent"]] == ["badge", "streak"]
    app.state.today = lambda: date(2026, 12, 24)  # one day missed (the 23rd): the streak is over
    assert client.get("/api/rewards").json()["streak"]["current"] == 0
    app.state.today = lambda: date(2026, 12, 23)  # yesterday's practice keeps a streak alive until today ends
    assert client.get("/api/rewards").json()["streak"]["current"] == 3


def test_levels_follow_lifetime_stars():
    assert rewards.level_of(0)["name"] == "Egg"
    assert rewards.level_of(5)["name"] == "Owlet"
    lv = rewards.level_of(10)
    assert lv["name"] == "Owlet" and lv["next_name"] == "Fledgling" and lv["next_at"] == 15 and lv["percent"] == 50
    assert rewards.level_of(500)["next_at"] is None and rewards.level_of(500)["percent"] == 100


# ---- treats --------------------------------------------------------------------------------------

def give_stars(settings, student_id, points, kind="test"):
    import sqlite3

    conn = sqlite3.connect(settings.db_path)
    conn.execute("INSERT INTO reward_events (student_id, kind, points, ref, day, created_at) VALUES (?, ?, ?, '', '2026-12-20', 'n')", (student_id, kind, points))
    conn.commit()
    conn.close()


def test_a_parent_sets_a_treat_and_the_child_asks_and_the_parent_gives_it(parent, client, settings):
    t = parent.post("/api/parent/rewards/treats", json={"title": "Ice cream trip", "cost": 5}).json()
    assert t["title"] == "Ice cream trip" and t["student_id"] is None
    mine = client.get("/api/rewards").json()
    assert [x["title"] for x in mine["treats"]] == ["Ice cream trip"] and mine["treats"][0]["can_afford"] is False
    assert client.post(f"/api/rewards/treats/{t['id']}/ask").status_code == 409  # not enough stars yet

    child_id = parent.get("/api/parent/children").json()[0]["id"]
    give_stars(settings, child_id, 7)
    claim = client.post(f"/api/rewards/treats/{t['id']}/ask")
    assert claim.status_code == 201 and claim.json()["status"] == "requested"
    assert client.post(f"/api/rewards/treats/{t['id']}/ask").status_code == 409  # already asked
    s = client.get("/api/rewards").json()
    assert (s["balance"], s["available"]) == (7, 2)  # 5 are held for the request

    overview = parent.get("/api/parent/rewards").json()
    assert overview["requests"][0]["child"] == "Aarav" and overview["children"][0]["available"] == 2
    done = parent.post(f"/api/parent/rewards/claims/{claim.json()['id']}", json={"decision": "given", "note": "Saturday!"}).json()
    assert done["status"] == "given"
    s = client.get("/api/rewards").json()
    assert (s["balance"], s["available"], s["lifetime"]) == (2, 2, 7)  # spent stars do not lower the level
    assert parent.post(f"/api/parent/rewards/claims/{claim.json()['id']}", json={"decision": "declined"}).status_code == 409


def test_a_declined_or_cancelled_request_keeps_the_stars(parent, client, settings):
    t = parent.post("/api/parent/rewards/treats", json={"title": "Extra story", "cost": 3}).json()
    child_id = parent.get("/api/parent/children").json()[0]["id"]
    give_stars(settings, child_id, 9)
    c = client.post(f"/api/rewards/treats/{t['id']}/ask").json()
    assert parent.post(f"/api/parent/rewards/claims/{c['id']}", json={"decision": "declined", "note": "Not today"}).status_code == 200
    assert client.get("/api/rewards").json()["available"] == 9
    c2 = client.post(f"/api/rewards/treats/{t['id']}/ask").json()
    assert client.delete(f"/api/rewards/claims/{c2['id']}").status_code == 204
    assert client.get("/api/rewards").json()["available"] == 9


def test_a_treat_can_be_for_one_child_and_only_the_owner_family_can_change_it(app, mailer, parent, client):
    add_child(parent, username="isha", first_name="Isha")
    ids = {c["first_name"]: c["id"] for c in parent.get("/api/parent/children").json()}
    t = parent.post("/api/parent/rewards/treats", json={"title": "Isha's treat", "cost": 5, "student_id": ids["Isha"]}).json()
    assert client.get("/api/rewards").json()["treats"] == []  # Aarav doesn't see Isha's treat
    stranger = TestClient(app)
    sign_up(stranger, mailer, email="other@example.com")
    assert stranger.patch(f"/api/parent/rewards/treats/{t['id']}", json={"cost": 1}).status_code == 404
    assert stranger.post("/api/parent/rewards/treats", json={"title": "x", "cost": 1, "student_id": ids["Isha"]}).status_code == 404
    assert client.post("/api/parent/rewards/treats", json={"title": "x", "cost": 1}).status_code == 403  # a child can't set treats
    assert parent.patch(f"/api/parent/rewards/treats/{t['id']}", json={"cost": 7, "active": False}).json()["cost"] == 7
    assert parent.delete(f"/api/parent/rewards/treats/{t['id']}").status_code == 204


def test_a_parent_can_read_a_childs_rewards_but_a_child_cannot_read_the_parents(parent, client):
    child_id = parent.get("/api/parent/children").json()[0]["id"]
    assert parent.get(f"/api/parent/children/{child_id}/rewards").json()["level"]["name"] == "Egg"
    assert client.get(f"/api/parent/children/{child_id}/rewards").status_code == 403
    assert client.get("/api/parent/rewards").status_code == 403


def test_streak_bonuses_grow_with_the_run():
    assert rewards.STREAK_BONUS == {3: 5, 7: 10, 14: 20, 30: 40}


# ---- reports -------------------------------------------------------------------------------------

def report_and_decide(client, admin, qid, decision):
    assert client.post(f"/api/questions/{qid}/report", json={"text": "The answer should be B, the book says so."}).status_code == 201
    rep = next(r for r in admin.get("/api/admin/reports?status=open").json() if r["question_id"] == qid) if False else admin.get("/api/admin/reports?status=open").json()[0]
    assert admin.post(f"/api/admin/reports/{rep['id']}/decide", json={"decision": decision}).status_code == 200


def test_a_report_the_owner_accepts_earns_two_stars(client, admin):
    report_and_decide(client, admin, "g6-ss-ch01-mcq-001", "accepted")
    s = client.get("/api/rewards").json()
    assert s["balance"] == 2 and s["recent"][0]["kind"] == "report" and s["recent"][0]["points"] == 2
    assert "You earned 2 stars" in client.get("/api/notices").json()[0]["body"]


def test_a_report_the_owner_rejects_earns_nothing(client, admin):
    report_and_decide(client, admin, "g6-ss-ch01-mcq-002", "rejected")
    assert client.get("/api/rewards").json()["balance"] == 0


# ---- telling the parent ---------------------------------------------------------------------------

def test_a_childs_treat_request_notifies_the_parent_in_the_bell_and_by_email(parent, client, settings, mailer):
    t = parent.post("/api/parent/rewards/treats", json={"title": "Ice cream trip", "cost": 50}).json()
    child_id = parent.get("/api/parent/children").json()[0]["id"]
    give_stars(settings, child_id, 70)
    mailer.sent.clear()
    claim = client.post(f"/api/rewards/treats/{t['id']}/ask").json()
    [n] = parent.get("/api/notices").json()
    assert n["kind"] == "treat_asked" and "Aarav would like" in n["title"] and "Ice cream trip" in n["body"] and "70 stars" in n["body"]
    [(to, subject, body)] = mailer.sent
    assert to == "priya@example.com" and "Ice cream trip" in subject and "/parent/rewards/" in body
    assert client.get("/api/notices").json() == []  # the child isn't shown the parent's notice

    # deciding closes the notice
    parent.post(f"/api/parent/rewards/claims/{claim['id']}", json={"decision": "given"})
    assert parent.get("/api/notices").json() == []


def test_cancelling_a_request_takes_the_parents_notice_away(parent, client, settings):
    t = parent.post("/api/parent/rewards/treats", json={"title": "Extra story", "cost": 10}).json()
    give_stars(settings, parent.get("/api/parent/children").json()[0]["id"], 30)
    c = client.post(f"/api/rewards/treats/{t['id']}/ask").json()
    assert len(parent.get("/api/notices").json()) == 1
    client.delete(f"/api/rewards/claims/{c['id']}")
    assert parent.get("/api/notices").json() == []


def test_a_failing_mailbox_never_blocks_the_childs_request(parent, client, settings, mailer):
    t = parent.post("/api/parent/rewards/treats", json={"title": "Film night", "cost": 5}).json()
    give_stars(settings, parent.get("/api/parent/children").json()[0]["id"], 30)
    mailer.sent.clear()
    mailer.fail = True
    assert client.post(f"/api/rewards/treats/{t['id']}/ask").status_code == 201
    assert len(parent.get("/api/notices").json()) == 1 and mailer.sent == []


def test_another_family_does_not_see_the_notice(app, mailer, parent, client, settings):
    t = parent.post("/api/parent/rewards/treats", json={"title": "Ice cream", "cost": 5}).json()
    give_stars(settings, parent.get("/api/parent/children").json()[0]["id"], 30)
    client.post(f"/api/rewards/treats/{t['id']}/ask")
    other = TestClient(app)
    sign_up(other, mailer, email="other@example.com")
    assert other.get("/api/notices").json() == []


def test_a_parent_who_turned_email_reminders_off_gets_only_the_bell(parent, client, settings, mailer):
    assert parent.patch("/api/parent/notifications", json={"phone": "", "notify_email": False, "notify_whatsapp": False}).status_code == 200
    t = parent.post("/api/parent/rewards/treats", json={"title": "Film night", "cost": 5}).json()
    give_stars(settings, parent.get("/api/parent/children").json()[0]["id"], 30)
    mailer.sent.clear()
    client.post(f"/api/rewards/treats/{t['id']}/ask")
    assert len(parent.get("/api/notices").json()) == 1 and mailer.sent == []


def test_quick_wins_say_how_far_the_next_star_streak_badge_and_treat_are(client, parent):
    wins = client.get("/api/rewards").json()["quick_wins"]
    texts = " ".join(w["text"] for w in wins)
    assert "first star" in texts and "3 days in a row" in texts and "First round" in texts   # a new child: everything is ahead
    assert len(wins) <= 4 and all(w["emoji"] for w in wins)
