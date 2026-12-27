"""Run OwlMate on this Mac.

    python -m owlmate_local            # start the app and open it in the browser
    python -m owlmate_local --no-open  # start without opening a browser
    python -m owlmate_local check      # check every question file against the schema
    python -m owlmate_local create-admin   # make the app owner's login (once, at this Mac)
    python -m owlmate_local approve-all    # mark every undecided drafted question as reviewed (bulk)
    python -m owlmate_local reset-password  # set a new password (if email isn't working)
"""

from __future__ import annotations

import argparse
import getpass
import sys
import threading
import webbrowser
from pathlib import Path

from .config import Settings
from .qbank import load_bank


def check(settings: Settings) -> int:
    bank = load_bank(settings.data_dir, settings.schema_path, settings.kb_dir)
    for ch in bank.chapters.values():
        s = ch.summary()
        print(
            f"  {ch.source_file}: {len(ch.questions)} questions "
            f"({s['practice_count']} practice now, {s['pending_count']} awaiting a parent's review, "
            f"{s['later_count']} need AI grading later)"
        )
    for subject in sorted({sk["subject"] for sk in bank.skills.values()}):
        rows = bank.skill_coverage(subject)
        target = sum(r["target"] for r in rows)
        have = sum(sum(r["have"].values()) for r in rows)
        print(f"  {subject} skill map: {len(rows)} skills, {have} of {target} target questions made so far")
    if bank.problems:
        print(f"\n{len(bank.problems)} problem(s):")
        for p in bank.problems:
            print(f"  - {p}")
        return 1
    print(f"\nOK: {len(bank.chapters)} chapter(s), {len(bank.questions)} question(s).")
    return 0


def create_admin(settings: Settings) -> int:
    """Make the app owner's account. It can only be made here, at the terminal, so only whoever
    controls this Mac can become the owner."""
    from . import db
    from .students import (
        MIN_ADMIN_PASSWORD, clean, email_error, hash_password, normalise_email, password_error,
    )

    db.migrate(settings.db_path)
    email = normalise_email(input("Owner email (this is the login name): "))
    if problem := email_error(email):
        print(f"Not created: {problem}")
        return 1
    name = clean(input("Owner name: "))
    if not name or len(name) > 100:
        print("Not created: a name of 1 to 100 characters is needed.")
        return 1
    password = getpass.getpass(f"Password (hidden, at least {MIN_ADMIN_PASSWORD} characters): ")
    confirm = getpass.getpass("Type it again: ")
    if problem := password_error(password, confirm, email, MIN_ADMIN_PASSWORD):
        print(f"Not created: {problem[1]}")
        return 1
    with db.session(settings.db_path) as conn:
        if conn.execute("SELECT 1 FROM admins WHERE email = ?", (email,)).fetchone():
            print("Not created: an owner with that email already exists. Use reset-password to change theirs.")
            return 1
        conn.execute(
            "INSERT INTO admins (email, name, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (email, name, hash_password(password), db.now()),
        )
    print(f"Owner account created for {name}. Log in at /admin-login/ in the app.")
    return 0


def approve_all(settings: Settings) -> int:
    """Mark every drafted question that has no decision yet as reviewed, in bulk. Questions that were
    rejected stay rejected. Each is recorded as a bulk approval (not read one by one), attributed to
    the owner, so it can be told apart from the ones that were really read, and undone later."""
    from . import db
    from .qbank import is_draft, load_bank

    db.migrate(settings.db_path)
    bank = load_bank(settings.data_dir, settings.schema_path)
    with db.session(settings.db_path) as conn:
        decided = {r["question_id"] for r in conn.execute("SELECT question_id, content_hash FROM question_reviews")
                   if bank.hashes.get(r["question_id"]) == r["content_hash"]}
        todo = [q["id"] for ch in bank.chapters.values() for q in ch.questions if is_draft(q) and q["id"] not in decided]
        if not todo:
            print("Nothing to do: every drafted question already has a decision.")
            return 0
        print(f"This will make {len(todo)} drafted question(s) visible to children, WITHOUT reading them.")
        print("They will be marked as bulk approvals; you can undo any of them in the owner area.")
        if input("Type APPROVE ALL to continue: ").strip() != "APPROVE ALL":
            print("Cancelled. Nothing was changed.")
            return 1
        owner = conn.execute("SELECT id FROM admins ORDER BY id LIMIT 1").fetchone()
        stamp = db.now()
        for qid in todo:
            conn.execute(
                "INSERT INTO question_reviews (question_id, status, content_hash, admin_id, decided_at, method)"
                " VALUES (?, 'approved', ?, ?, ?, 'bulk')"
                " ON CONFLICT(question_id) DO UPDATE SET status = 'approved', content_hash = excluded.content_hash,"
                " admin_id = excluded.admin_id, decided_at = excluded.decided_at, method = 'bulk'",
                (qid, bank.hashes[qid], owner["id"] if owner else None, stamp),
            )
    print(f"Done: {len(todo)} question(s) marked as reviewed (bulk).")
    return 0


def reset_password(settings: Settings) -> int:
    """For when email isn't working: someone sitting at this Mac sets a new password for a
    parent, a child or the owner."""
    from . import db
    from .students import MIN_ADMIN_PASSWORD, MIN_CHILD_PASSWORD, hash_password, password_error

    db.migrate(settings.db_path)
    with db.session(settings.db_path) as conn:
        parents = conn.execute("SELECT id, email, first_name, last_name FROM parents ORDER BY id").fetchall()
        children = conn.execute(
            "SELECT id, username, first_name, last_name, parent_id FROM students ORDER BY id"
        ).fetchall()
        admins = conn.execute("SELECT id, email, name FROM admins ORDER BY id").fetchall()
        if not (parents or admins):
            print("No accounts yet.")
            return 1
        for a in admins:
            print(f"  a{a['id']}: owner {a['name']} <{a['email']}>")
        for p in parents:
            print(f"  p{p['id']}: parent {p['first_name']} {p['last_name']} <{p['email']}>")
            for c in (c for c in children if c["parent_id"] == p["id"]):
                print(f"    c{c['id']}: child {c['first_name']} {c['last_name']} (username: {c['username'] or 'not set'})")
        choice = input("Which account? Type a1, p1, c1 and so on: ").strip().lower()
        kind, number = choice[:1], choice[1:]
        table = {"a": "admins", "p": "parents", "c": "students"}.get(kind)
        pool = {"a": admins, "p": parents, "c": children}.get(kind, [])
        row = next((r for r in pool if str(r["id"]) == number), None)
        if table is None or row is None:
            print("No account with that name.")
            return 1
        password = getpass.getpass("New password (hidden): ")
        confirm = getpass.getpass("Type it again: ")
        login = row["username"] or "" if kind == "c" else row["email"]
        minimum = {"a": MIN_ADMIN_PASSWORD, "p": 8, "c": MIN_CHILD_PASSWORD}[kind]
        problem = password_error(password, confirm, login, minimum)
        if problem:
            print(f"Not changed: {problem[1]}")
            return 1
        conn.execute(f"UPDATE {table} SET password_hash = ? WHERE id = ?", (hash_password(password), row["id"]))
        owner_col = {"a": "admin_id", "p": "parent_id", "c": "student_id"}[kind]
        conn.execute(f"DELETE FROM sessions WHERE {owner_col} = ?", (row["id"],))
    name = row["first_name"] if kind != "a" else row["name"]
    print(f"Password changed for {name}. They can log in with it now.")
    return 0


def start_reminder_loop(app, every_seconds: int = 30 * 60) -> threading.Thread:
    """While the app is running, raise exam reminders and send the emails every half hour."""
    import time

    def loop() -> None:
        time.sleep(20)  # let the app finish starting
        while True:
            try:
                app.state.run_reminders()
            except Exception as exc:  # noqa: BLE001  (a bad run must not stop the next one)
                print(f"Reminders: this run failed ({type(exc).__name__}). Trying again later.")
            time.sleep(every_seconds)

    t = threading.Thread(target=loop, name="owlmate-reminders", daemon=True)
    t.start()
    return t


def eval_extract(settings: Settings, golden: str | None) -> int:
    """Read each hand-marked paper with the real AI and report how well it did (costs a little per paper)."""
    import json
    from datetime import datetime

    from . import knowledge
    from .ai import AiError, ClaudeClient
    from .config import DESKTOP_DIR
    from .qbank import SUBJECT_NAMES

    folder = Path(golden) if golden else DESKTOP_DIR / "evals" / "golden" / "papers"
    client = ClaudeClient(settings.ai)
    if not client.configured:
        print("The Claude API key isn't set. Add OWLMATE_ANTHROPIC_KEY to desktop/config.env first.")
        return 1
    if not any(folder.glob("*.expected.json")):
        print(f"No hand-marked papers in {folder}. See desktop/evals/golden/README.md.")
        return 1
    bank = load_bank(settings.data_dir, settings.schema_path, settings.kb_dir)

    def chapters_for(grade: int, subject: str) -> list[tuple[int, str]]:
        return [(c.chapter_no, c.title) for c in bank.chapters.values() if c.grade == grade and c.subject == subject]

    try:
        result = knowledge.evaluate(client, folder, chapters_for=chapters_for, subject_names=SUBJECT_NAMES, max_pages=settings.ai.max_pages)
    except AiError as exc:
        print(f"Stopped: {exc}")
        return 1
    print(f"Model {result['model']}, prompt {result['prompt_version']}\n")
    for p in result["papers"]:
        print(f"  {p['paper']}: " + (p["error"] if "error" in p else
              f"found {p['matched']} of {p['expected']} (recall {p['recall']}, precision {p['precision']}), "
              f"answers {p['answer_agreement']}, difficulty {p['difficulty_exact']} (within one {p['difficulty_within_one']}), "
              f"marks {p['marks_agreement']}, chapter {p['chapter_agreement']}"))
    print(f"\nOverall: {json.dumps(result['overall'])}")
    out = DESKTOP_DIR / "evals" / "results"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"extract-{datetime.now():%Y%m%d-%H%M%S}.json"
    path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"Saved to {path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="owlmate_local", description="OwlMate on this Mac")
    parser.add_argument("command", nargs="?", default="serve", choices=["serve", "check", "create-admin", "approve-all", "reset-password", "send-reminders", "eval-extract"])
    parser.add_argument("--golden", default=None, help="eval-extract: the folder of hand-marked papers (default: evals/golden/papers)")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-open", action="store_true", help="don't open the browser")
    parser.add_argument(
        "--host", default="127.0.0.1",
        help="who can reach the app. The default, 127.0.0.1, is this computer only. Use 0.0.0.0 to let a phone "
             "on the same Wi-Fi open reminder links; see desktop/README.md, 'Reminders', before you do.",
    )
    args = parser.parse_args(argv)
    settings = Settings.from_env()

    if args.command == "check":
        return check(settings)
    if args.command == "create-admin":
        return create_admin(settings)
    if args.command == "approve-all":
        return approve_all(settings)
    if args.command == "reset-password":
        return reset_password(settings)
    if args.command == "eval-extract":
        return eval_extract(settings, args.golden)
    if args.command == "send-reminders":
        from .app import create_app

        result = create_app(settings).state.run_reminders()
        print(f"Reminders: {result['alerts_made']} new alert(s), {result['email']} email(s), "
              f"{result['whatsapp']} WhatsApp message(s) sent.")
        for failure in result["failed"]:
            print(f"  could not send: {failure}")
        return 1 if result["failed"] else 0

    import uvicorn

    from .app import create_app

    app = create_app(settings)
    if not (settings.ui_dir / "index.html").is_file():
        print("\nThe screens haven't been built yet, so the browser will show instructions.")
        print("To build them (needs Node 22+, once):  cd ui && npm install && npm run build\n")
    url = f"http://127.0.0.1:{args.port}/"
    print(f"OwlMate is running at {url}  (press Ctrl+C to stop)")
    print(f"Progress is saved in {settings.db_path}")
    if not args.no_open:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    if args.host != "127.0.0.1":
        print(f"\nWARNING: anyone on your network can open OwlMate at http://<this computer>:{args.port}/.")
        print("Pages use plain http, so passwords can be read by others on the same Wi-Fi.\n")
    start_reminder_loop(app)
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
