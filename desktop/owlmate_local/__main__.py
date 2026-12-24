"""Run OwlMate on this Mac.

    python -m owlmate_local            # start the app and open it in the browser
    python -m owlmate_local --no-open  # start without opening a browser
    python -m owlmate_local check      # check every question file against the schema
    python -m owlmate_local reset-password  # set a new password (if email isn't working)
"""

from __future__ import annotations

import argparse
import getpass
import sys
import threading
import webbrowser

from .config import Settings
from .qbank import load_bank


def check(settings: Settings) -> int:
    bank = load_bank(settings.data_dir, settings.schema_path)
    for ch in bank.chapters.values():
        s = ch.summary()
        print(
            f"  {ch.source_file}: {len(ch.questions)} questions "
            f"({s['practice_count']} practice now, {s['pending_count']} awaiting a parent's review, "
            f"{s['later_count']} need AI grading later)"
        )
    if bank.problems:
        print(f"\n{len(bank.problems)} problem(s):")
        for p in bank.problems:
            print(f"  - {p}")
        return 1
    print(f"\nOK: {len(bank.chapters)} chapter(s), {len(bank.questions)} question(s).")
    return 0


def reset_password(settings: Settings) -> int:
    """For when email isn't working: a parent, sitting at this Mac, sets a new password for a
    parent account or a child's."""
    from . import db
    from .students import MIN_CHILD_PASSWORD, hash_password, password_error

    db.migrate(settings.db_path)
    with db.session(settings.db_path) as conn:
        parents = conn.execute("SELECT id, email, first_name, last_name FROM parents ORDER BY id").fetchall()
        children = conn.execute(
            "SELECT id, username, first_name, last_name, parent_id FROM students ORDER BY id"
        ).fetchall()
        if not parents:
            print("No accounts yet.")
            return 1
        for p in parents:
            print(f"  p{p['id']}: parent {p['first_name']} {p['last_name']} <{p['email']}>")
            for c in (c for c in children if c["parent_id"] == p["id"]):
                print(f"    c{c['id']}: child {c['first_name']} {c['last_name']} (username: {c['username'] or 'not set'})")
        choice = input("Which account? Type p1, c1 and so on: ").strip().lower()
        kind, _, number = choice[:1], "", choice[1:]
        table = {"p": "parents", "c": "students"}.get(kind)
        row = next((r for r in (parents if kind == "p" else children) if str(r["id"]) == number), None)
        if table is None or row is None:
            print("No account with that name.")
            return 1
        password = getpass.getpass("New password (hidden): ")
        confirm = getpass.getpass("Type it again: ")
        login = row["email"] if kind == "p" else (row["username"] or "")
        problem = password_error(password, confirm, login, MIN_CHILD_PASSWORD if kind == "c" else 8)
        if problem:
            print(f"Not changed: {problem[1]}")
            return 1
        conn.execute(f"UPDATE {table} SET password_hash = ? WHERE id = ?", (hash_password(password), row["id"]))
        conn.execute(f"DELETE FROM sessions WHERE {'parent_id' if kind == 'p' else 'student_id'} = ?", (row["id"],))
    print(f"Password changed for {row['first_name']}. They can log in with it now.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="owlmate_local", description="OwlMate on this Mac")
    parser.add_argument("command", nargs="?", default="serve", choices=["serve", "check", "reset-password"])
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-open", action="store_true", help="don't open the browser")
    args = parser.parse_args(argv)
    settings = Settings.from_env()

    if args.command == "check":
        return check(settings)
    if args.command == "reset-password":
        return reset_password(settings)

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
    # 127.0.0.1 only: the app has no sign-in, so it must not be reachable from the network.
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())
