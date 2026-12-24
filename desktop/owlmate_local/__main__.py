"""Run OwlMate on this Mac.

    python -m owlmate_local            # start the app and open it in the browser
    python -m owlmate_local --no-open  # start without opening a browser
    python -m owlmate_local check      # check every question file against the schema
    python -m owlmate_local create-admin   # make the app owner's login (once, at this Mac)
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="owlmate_local", description="OwlMate on this Mac")
    parser.add_argument("command", nargs="?", default="serve", choices=["serve", "check", "create-admin", "reset-password"])
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-open", action="store_true", help="don't open the browser")
    args = parser.parse_args(argv)
    settings = Settings.from_env()

    if args.command == "check":
        return check(settings)
    if args.command == "create-admin":
        return create_admin(settings)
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
