# OwlMate on this Mac (local-first)

Chapter practice for CBSE Grade 6, running entirely on one Mac: one Python process, SQLite,
and the JSON question bank in [`../data`](../data). No sign-in and no internet needed.
The plan and the rules are in [docs/blueprint/phases.md](../docs/blueprint/phases.md).

## First time

```bash
cd desktop
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
```

## Run it

```bash
cd desktop
.venv/bin/python -m owlmate_local
```

It opens <http://127.0.0.1:8765/> in your browser. Press Ctrl+C in the terminal to stop.
It only listens on this Mac (127.0.0.1), not the home network.

## Email setup (once)

Registering sends a 6-digit code to the student's email, so the app needs a mailbox to send
from. Nothing leaves this Mac except those emails, sent through your own mail account.

1. Make a mail account for this (a free Gmail works) and, for Gmail, turn on 2-Step
   Verification, then create an **App password** at <https://myaccount.google.com/apppasswords>.
2. Create your settings file and fill it in. Open it in a text editor; the file explains each line:
   ```bash
   cd desktop
   cp config.example.env config.env
   chmod 600 config.env
   ```
3. Restart the app. The Register page warns you if email isn't set up.

`config.env` holds the app password, so it is ignored by git: never commit it or paste it in a
chat. If it leaks, revoke the app password on the Google page and make a new one.

## Students

Click **Register**: first name, last name, the student's email, school, board (CBSE, ICSE, State
board or Other), grade and a password (8+ characters), plus optional section, date of birth and
parent's email. We email a 6-digit code (valid 15 minutes, 5 tries); typing it confirms the email
and logs in. After that, **Log in** with email and password, and **Log out** (top right) when done.

- **Forgot your password?** on the login page emails a code to choose a new one.
- Wrong passwords lock that email out for a minute after 5 tries.
- Each student has their own rounds and progress, and sees only their own grade's chapters.
- If email isn't working, set a password directly from the `desktop` folder:
  ```bash
  .venv/bin/python -m owlmate_local reset-password
  ```
- Rounds played before registration existed go to the first student who confirms their email.

This keeps siblings out of each other's progress. It isn't a defence against someone with full
access to the Mac, who can read the database file.

## Where things are

| What | Where |
|---|---|
| Questions | `data/grade<N>/<subject>/chNN.json`, checked against `data/schemas/question.schema.json` |
| Students and progress | `desktop/var/owlmate.db` (SQLite, not in git) |
| Mail login | `desktop/config.env` (not in git; copy of `config.example.env`) |
| Backups | `desktop/var/backups/`, made from the Progress page; copy them somewhere safe |
| Pages | `desktop/web/` (plain HTML, CSS and JavaScript, no build step) |

To restore a backup: stop the app, copy the backup over `desktop/var/owlmate.db`, start it again.

## Adding questions

1. Add or edit `data/grade6/<subject>/chNN.json` (same layout as `social-science/ch08.json`).
2. Check it:
   ```bash
   .venv/bin/python -m owlmate_local check
   ```
3. Restart the app, or `curl -X POST http://127.0.0.1:8765/api/reload`.

Only `mcq` and `true_false` questions are practised for now. Written types (`short`, `long`,
`source_based`) are loaded and counted, and will be graded by AI in Phase 3.

## Tests

```bash
.venv/bin/python -m pytest
```
