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
            f"({s['practice_count']} practice now, {s['later_count']} need AI grading later)"
        )
    if bank.problems:
        print(f"\n{len(bank.problems)} problem(s):")
        for p in bank.problems:
            print(f"  - {p}")
        return 1
    print(f"\nOK: {len(bank.chapters)} chapter(s), {len(bank.questions)} question(s).")
    return 0


def reset_password(settings: Settings) -> int:
    """For when email isn't working: a parent, sitting at this Mac, sets a new password."""
    from . import db
    from .students import hash_password, password_error

    db.migrate(settings.db_path)
    with db.session(settings.db_path) as conn:
        rows = conn.execute("SELECT id, email, first_name, last_name FROM students ORDER BY id").fetchall()
        if not rows:
            print("No students registered yet.")
            return 1
        for r in rows:
            print(f"  {r['id']}: {r['first_name']} {r['last_name']} <{r['email']}>")
        choice = input("Number of the student: ").strip()
        row = next((r for r in rows if str(r["id"]) == choice), None)
        if row is None:
            print("No student with that number.")
            return 1
        password = getpass.getpass("New password (hidden): ")
        confirm = getpass.getpass("Type it again: ")
        problem = password_error(password, confirm, row["email"])
        if problem:
            print(f"Not changed: {problem[1]}")
            return 1
        conn.execute("UPDATE students SET password_hash = ? WHERE id = ?", (hash_password(password), row["id"]))
        conn.execute("DELETE FROM sessions WHERE student_id = ?", (row["id"],))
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
