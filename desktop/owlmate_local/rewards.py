"""Rewards for students: stars for test scores, streaks, badges and helping fix questions, levels, and treats a
parent sets.

How stars are earned (nothing is paid for answering one question, so there is nothing to gain from guessing):
- A finished test earns stars for its score: 85% or more of the questions right is 1 star, 95% or more is 2 stars,
  and 100% is 3 stars. A test has at least 5 questions; a round that only retries earlier mistakes earns no stars
  (the answers are already known); unanswered questions count as not right.
- Stars from tests stop at 12 a day, so there is nothing to gain from taking tests all day.
- Practising on days in a row earns a streak bonus: 3 days +5, 7 days +10, 14 days +20, 30 days +40.
- Each new badge earns 5 stars.
- Each report about a wrong or out-of-syllabus question that the app owner accepts earns 2 stars.
Stars can be spent on treats a parent sets; the parent gives the treat. Spending never lowers a level.
"""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from typing import Any

TIERS = [(100.0, 3), (95.0, 2), (85.0, 1)]  # (score of at least this many percent, stars)
TEST_MIN_QUESTIONS = 5     # fewer questions than this is practice, not a test
DAILY_CAP = 12             # most stars from tests in one day
MASTER_MIN_QUESTIONS = 8   # a topic needs at least this many questions to be "mastered"
STREAK_BONUS = {3: 5, 7: 10, 14: 20, 30: 40}  # days in a row: bonus stars
BADGE_BONUS = 5            # stars for each new badge
REPORT_STARS = 2           # stars for each report the app owner accepts

LEVELS = [
    (0, "Egg", "🥚"),
    (5, "Owlet", "🐣"),
    (15, "Fledgling", "🪺"),
    (40, "Night owl", "🦉"),
    (90, "Wise owl", "🌟"),
    (200, "Great horned owl", "👑"),
]

BADGES: list[dict[str, str]] = [
    {"id": "first_round", "name": "First round", "emoji": "🎯", "text": "Finish your first round of practice."},
    {"id": "answers_10", "name": "Getting going", "emoji": "🌱", "text": "Answer 10 questions."},
    {"id": "answers_100", "name": "Century", "emoji": "💯", "text": "Answer 100 questions."},
    {"id": "answers_500", "name": "Question explorer", "emoji": "🧭", "text": "Answer 500 questions."},
    {"id": "streak_3", "name": "3-day streak", "emoji": "🔥", "text": "Practise 3 days in a row."},
    {"id": "streak_7", "name": "Week streak", "emoji": "📅", "text": "Practise 7 days in a row."},
    {"id": "streak_30", "name": "30-day streak", "emoji": "🏅", "text": "Practise 30 days in a row."},
    {"id": "star_test", "name": "Perfect test", "emoji": "💫", "text": "Score 100% in a test of 5 or more questions."},
    {"id": "all_rounder", "name": "All-rounder", "emoji": "🌈", "text": "Answer questions in 3 different subjects."},
    {"id": "topic_master", "name": "Topic master", "emoji": "🏆", "text": "Get every question of a topic right (a topic with at least 8 questions)."},
]
BADGE_BY_ID = {b["id"]: b for b in BADGES}

KIND_TEXT = {"test": "A test", "spent": "A treat", "practice": "Practice", "streak": "A streak bonus",
             "badge": "A new badge", "report": "A question you helped fix"}


def stars_for(percent: float) -> int:
    """1 star from 85%, 2 from 95%, 3 for 100%."""
    return next((n for need, n in TIERS if percent >= need), 0)


# ---- reading the ledger -----------------------------------------------------------------------------

def add_event(conn: sqlite3.Connection, student_id: int, kind: str, points: int, ref: str, day: str, now: str) -> None:
    conn.execute("INSERT INTO reward_events (student_id, kind, points, ref, day, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                 (student_id, kind, points, ref, day, now))


def totals(conn: sqlite3.Connection, student_id: int) -> dict[str, int]:
    row = conn.execute(
        "SELECT COALESCE(SUM(points), 0) AS balance, COALESCE(SUM(CASE WHEN points > 0 THEN points END), 0) AS lifetime"
        " FROM reward_events WHERE student_id = ?", (student_id,)).fetchone()
    reserved = conn.execute("SELECT COALESCE(SUM(cost), 0) FROM reward_claims WHERE student_id = ? AND status = 'requested'",
                            (student_id,)).fetchone()[0]
    return {"balance": row["balance"], "lifetime": row["lifetime"], "reserved": reserved,
            "available": row["balance"] - reserved}


def level_of(lifetime: int) -> dict[str, Any]:
    idx = max(i for i, (need, _, _) in enumerate(LEVELS) if lifetime >= need)
    need, name, emoji = LEVELS[idx]
    nxt = LEVELS[idx + 1] if idx + 1 < len(LEVELS) else None
    return {
        "number": idx + 1, "name": name, "emoji": emoji, "from": need,
        "next_name": nxt[1] if nxt else None, "next_at": nxt[0] if nxt else None,
        "percent": 100 if nxt is None else round(100 * (lifetime - need) / (nxt[0] - need)),
    }


def practice_days(conn: sqlite3.Connection, student_id: int) -> list[date]:
    rows = conn.execute("SELECT DISTINCT day FROM reward_events WHERE student_id = ? AND kind = 'practice' ORDER BY day",
                        (student_id,)).fetchall()
    return [date.fromisoformat(r["day"]) for r in rows]


def streak(conn: sqlite3.Connection, student_id: int, today: date) -> dict[str, Any]:
    """Days in a row with practice. Today not yet practised does not break a streak that ran up to yesterday."""
    days = practice_days(conn, student_id)
    have = set(days)
    best = run = 0
    prev: date | None = None
    for d in days:
        run = run + 1 if prev is not None and d - prev == timedelta(days=1) else 1
        best = max(best, run)
        prev = d
    cursor = today if today in have else today - timedelta(days=1)
    current = 0
    while cursor in have:
        current += 1
        cursor -= timedelta(days=1)
    start = (cursor + timedelta(days=1)).isoformat() if current else ""
    return {"current": current, "best": best, "practised_today": today in have, "start": start}


# ---- awarding -------------------------------------------------------------------------------------

def on_answer(
    conn: sqlite3.Connection, student: sqlite3.Row, question: dict[str, Any], *, is_correct: bool, round_id: int,
    written: bool, today: date, now: str,
) -> dict[str, Any]:
    """An answer earns no stars on its own. It marks today as a practice day (for the streak) and may earn a badge."""
    sid, day = student["id"], today.isoformat()
    if not conn.execute("SELECT 1 FROM reward_events WHERE student_id = ? AND day = ? AND kind = 'practice' LIMIT 1", (sid, day)).fetchone():
        add_event(conn, sid, "practice", 0, "", day, now)
    return {"points": 0, "stars": 0, **_milestones(conn, student, today, now, full=False)}


def on_finish(
    conn: sqlite3.Connection, student: sqlite3.Row, round_id: int, *, today: date, now: str,
    chapters_live: Any = None,
) -> dict[str, Any]:
    """The stars for a finished test (once), then any badges, including the ones that need the whole bank."""
    sid, day = student["id"], today.isoformat()
    rnd = conn.execute("SELECT kind, question_ids FROM rounds WHERE id = ?", (round_id,)).fetchone()
    import json

    total = len(json.loads(rnd["question_ids"]))
    right = conn.execute("SELECT COALESCE(SUM(is_correct), 0) FROM answers WHERE round_id = ?", (round_id,)).fetchone()[0]
    percent = round(100 * right / total) if total else 0
    out: dict[str, Any] = {"points": 0, "stars": 0, "percent": percent, "counted": True, "why": None}
    if rnd["kind"] == "retry_wrong":
        out.update(counted=False, why="retry")
    elif total < TEST_MIN_QUESTIONS:
        out.update(counted=False, why="short")
    elif not conn.execute("SELECT 1 FROM reward_events WHERE student_id = ? AND kind = 'test' AND ref LIKE ?", (sid, f"{round_id}:%")).fetchone():
        stars = stars_for(100 * right / total)  # the exact share, not the rounded percent
        used = conn.execute("SELECT COALESCE(SUM(points), 0) FROM reward_events WHERE student_id = ? AND day = ? AND kind = 'test'",
                            (sid, day)).fetchone()[0]
        given = min(stars, max(DAILY_CAP - used, 0))
        if given < stars:
            out["why"] = "cap"
        # kept even at 0 stars, so the same round is never scored twice
        add_event(conn, sid, "test", given, f"{round_id}:{percent}", day, now)
        out.update(points=given, stars=given)
    extra = _milestones(conn, student, today, now, full=True, chapters_live=chapters_live)
    out["points"] += extra["points"]
    out["badges"], out["streak_bonus"] = extra["badges"], extra["streak_bonus"]
    return out


def on_marked_test(
    conn: sqlite3.Connection, student: sqlite3.Row, assignment_id: int, *, awarded: float, total_marks: float, questions: int,
    today: date, now: str, chapters_live: Any = None,
) -> dict[str, Any]:
    """The stars for a practice test a parent marked by hand, once per test, by the share of its marks earned (the same tiers as
    any test: 85% one star, 95% two, 100% three). A re-mark never pays again. Shares the day's cap with other tests."""
    sid, day = student["id"], today.isoformat()
    exact = 100 * awarded / total_marks if total_marks else 0.0
    percent = round(exact)
    out: dict[str, Any] = {"points": 0, "stars": 0, "percent": percent, "counted": True, "why": None}
    if questions < TEST_MIN_QUESTIONS:
        out.update(counted=False, why="short")
    elif not conn.execute("SELECT 1 FROM reward_events WHERE student_id = ? AND kind = 'test' AND ref LIKE ?", (sid, f"paper{assignment_id}:%")).fetchone():
        stars = stars_for(exact)
        used = conn.execute("SELECT COALESCE(SUM(points), 0) FROM reward_events WHERE student_id = ? AND day = ? AND kind = 'test'",
                            (sid, day)).fetchone()[0]
        given = min(stars, max(DAILY_CAP - used, 0))
        if given < stars:
            out["why"] = "cap"
        add_event(conn, sid, "test", given, f"paper{assignment_id}:{percent}", day, now)  # kept at 0 stars too, so it is never paid twice
        out.update(points=given, stars=given)
    extra = _milestones(conn, student, today, now, full=True, chapters_live=chapters_live)
    out["points"] += extra["points"]
    out["badges"], out["streak_bonus"] = extra["badges"], extra["streak_bonus"]
    return out


def on_report_accepted(conn: sqlite3.Connection, student_id: int, report_id: int, *, today: date, now: str) -> int:
    """REPORT_STARS for a report the app owner accepted (once per report). Returns the stars, 0 if already given."""
    if conn.execute("SELECT 1 FROM reward_events WHERE student_id = ? AND kind = 'report' AND ref = ?", (student_id, str(report_id))).fetchone():
        return 0
    add_event(conn, student_id, "report", REPORT_STARS, str(report_id), today.isoformat(), now)
    return REPORT_STARS


def _milestones(conn: sqlite3.Connection, student: sqlite3.Row, today: date, now: str, *, full: bool, chapters_live: Any = None) -> dict[str, Any]:
    """Streak bonuses and new badges, each paid once. Returns the stars they earned and the new badges."""
    sid, day = student["id"], today.isoformat()
    s = streak(conn, sid, today)
    points = 0
    streak_bonus = 0
    for n, bonus in STREAK_BONUS.items():
        ref = f"{n}:{s['start']}"  # one bonus per milestone of each run of days
        if s["current"] >= n and not conn.execute("SELECT 1 FROM reward_events WHERE student_id = ? AND kind = 'streak' AND ref = ?", (sid, ref)).fetchone():
            add_event(conn, sid, "streak", bonus, ref, day, now)
            points += bonus
            streak_bonus += bonus
    have = {r["badge_id"] for r in conn.execute("SELECT badge_id FROM reward_badges WHERE student_id = ?", (sid,))}
    answers = conn.execute("SELECT COUNT(*) FROM answers a JOIN rounds r ON r.id = a.round_id WHERE r.student_id = ?", (sid,)).fetchone()[0]
    checks = {
        "answers_10": answers >= 10, "answers_100": answers >= 100, "answers_500": answers >= 500,
        "streak_3": s["best"] >= 3, "streak_7": s["best"] >= 7, "streak_30": s["best"] >= 30,
        "star_test": conn.execute("SELECT COUNT(*) FROM reward_events WHERE student_id = ? AND kind = 'test' AND points >= 3", (sid,)).fetchone()[0] >= 1,
    }
    if full:
        checks["first_round"] = conn.execute("SELECT COUNT(*) FROM rounds WHERE student_id = ? AND finished_at IS NOT NULL", (sid,)).fetchone()[0] >= 1
        if chapters_live is not None:
            checks["all_rounder"] = len(chapters_live["subjects_answered"](conn, sid)) >= 3
            checks["topic_master"] = chapters_live["has_mastered_topic"](conn, sid)
    earned: list[str] = []
    for bid, ok in checks.items():
        if ok and bid not in have:
            conn.execute("INSERT INTO reward_badges (student_id, badge_id, earned_at) VALUES (?, ?, ?)", (sid, bid, now))
            add_event(conn, sid, "badge", BADGE_BONUS, bid, day, now)
            points += BADGE_BONUS
            earned.append(bid)
    return {"points": points, "badges": [BADGE_BY_ID[b] for b in earned], "streak_bonus": streak_bonus}


# ---- the summary a page draws ---------------------------------------------------------------------

def summary(conn: sqlite3.Connection, student: sqlite3.Row, today: date) -> dict[str, Any]:
    sid = student["id"]
    t = totals(conn, sid)
    earned = {r["badge_id"]: r["earned_at"] for r in conn.execute("SELECT badge_id, earned_at FROM reward_badges WHERE student_id = ?", (sid,))}
    recent = []
    for r in conn.execute("SELECT * FROM reward_events WHERE student_id = ? AND kind != 'practice' AND (points != 0 OR kind = 'test')"
                          " ORDER BY id DESC LIMIT 12", (sid,)):
        pct = r["ref"].split(":")[1] if r["kind"] == "test" and ":" in r["ref"] else None
        detail = (f"scored {pct}%" if pct else BADGE_BY_ID[r["ref"]]["name"] if r["kind"] == "badge" and r["ref"] in BADGE_BY_ID else None)
        recent.append({"kind": r["kind"], "label": KIND_TEXT.get(r["kind"], r["kind"]), "points": r["points"], "day": r["day"], "detail": detail})
    today_stars = conn.execute("SELECT COALESCE(SUM(points), 0) FROM reward_events WHERE student_id = ? AND day = ? AND kind = 'test'",
                               (sid, today.isoformat())).fetchone()[0]
    return {
        **t, "level": level_of(t["lifetime"]), "streak": streak(conn, sid, today),
        "today": {"stars": today_stars, "cap": DAILY_CAP},
        "badges": [{**b, "earned_at": earned.get(b["id"])} for b in BADGES],
        "recent": recent,
        "how": {
            "tiers": [{"percent": int(p), "stars": n} for p, n in sorted(TIERS)], "min_questions": TEST_MIN_QUESTIONS, "cap": DAILY_CAP,
            "streaks": [{"days": d, "bonus": b} for d, b in STREAK_BONUS.items()], "badge": BADGE_BONUS, "report": REPORT_STARS,
        },
    }


# ---- quick wins: how far the next star, streak bonus, badge or treat is -------------------------------------------------

def quick_wins(conn: sqlite3.Connection, student: sqlite3.Row, today: date, s: dict[str, Any], treats: list[dict[str, Any]] | None = None) -> list[dict[str, str]]:
    """A few short, friendly goals that are close: the next star from a test, the next streak bonus, the nearest badge and the
    nearest treat. `s` is the summary (stars and badges so far); `treats` are the child's treats with their cost."""
    sid = student["id"]
    wins: list[dict[str, str]] = []
    # the next star from a test
    last = conn.execute("SELECT ref FROM reward_events WHERE student_id = ? AND kind = 'test' ORDER BY id DESC LIMIT 1", (sid,)).fetchone()
    percent = int(last["ref"].split(":")[1]) if last and ":" in last["ref"] else None
    if percent is None:
        wins.append({"emoji": "⭐", "text": f"Finish a round of {TEST_MIN_QUESTIONS} or more questions and get {int(TIERS[-1][0])}% right to earn your first star."})
    else:
        need = next(((p, n) for p, n in sorted(TIERS) if percent < p), None)
        if need:
            wins.append({"emoji": "⭐", "text": f"Your last round was {percent}%. Get {int(need[0])}% right in a round of {TEST_MIN_QUESTIONS}+ questions for "
                                                f"{'a star' if need[1] == 1 else f'{need[1]} stars'}."})
        else:
            wins.append({"emoji": "⭐", "text": "Your last round was perfect! Do it again for 3 more stars."})
    # the next streak bonus
    st = s["streak"]
    nxt = next(((d, b) for d, b in sorted(STREAK_BONUS.items()) if d > st["current"]), None)
    if nxt:
        days, bonus = nxt
        left = days - st["current"]
        keep = "" if st["practised_today"] or st["current"] == 0 else " Practise today to keep your streak."
        wins.append({"emoji": "🔥", "text": (f"Practise {days} days in a row for +{bonus} stars." if st["current"] == 0
                                              else f"{left} more day{'s' if left != 1 else ''} in a row for +{bonus} stars.{keep}")})
    # the nearest badge
    earned = {b["id"] for b in s["badges"] if b.get("earned_at")}
    answers = conn.execute("SELECT COUNT(*) FROM answers a JOIN rounds r ON r.id = a.round_id WHERE r.student_id = ?", (sid,)).fetchone()[0]
    rounds = conn.execute("SELECT COUNT(*) FROM rounds WHERE student_id = ? AND finished_at IS NOT NULL", (sid,)).fetchone()[0]
    near: list[tuple[int, str, str]] = []
    if "first_round" not in earned and rounds == 0:
        near.append((1, "🎯", "Finish your first round to win the First round badge (+5 stars)."))
    for bid, n in (("answers_10", 10), ("answers_100", 100), ("answers_500", 500)):
        if bid not in earned and answers < n:
            near.append((n - answers, BADGE_BY_ID[bid]["emoji"], f"Answer {n - answers} more question{'s' if n - answers != 1 else ''} to win the {BADGE_BY_ID[bid]['name']} badge (+5 stars)."))
            break
    if "star_test" not in earned:
        near.append((50, "💫", "Get every question right in a round of 5 or more to win the Perfect test badge (+5 stars)."))
    if near:
        near.sort()
        wins.append({"emoji": near[0][1], "text": near[0][2]})
    # the nearest treat
    mine = [t for t in (treats or []) if t.get("active", True)]
    ahead = sorted((t for t in mine if t["cost"] > s["available"]), key=lambda t: t["cost"])
    if ahead:
        gap = ahead[0]["cost"] - s["available"]
        wins.append({"emoji": "🎁", "text": f"{gap} more star{'s' if gap != 1 else ''} to ask for “{ahead[0]['title']}”."})
    elif any(t["cost"] <= s["available"] and not t.get("asked") for t in mine):
        best = max((t for t in mine if t["cost"] <= s["available"] and not t.get("asked")), key=lambda t: t["cost"])
        wins.append({"emoji": "🎁", "text": f"You have enough stars to ask for “{best['title']}”!"})
    return wins[:4]
