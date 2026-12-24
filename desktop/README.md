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

## Accounts: parents and children

There are two kinds of login, and they are kept apart:

- **A parent** registers with their own email and a password (8+ characters). We email a 6-digit
  code (valid 15 minutes, 5 tries); typing it confirms the email and logs in. The parent then
  **adds their children**, as many as they like: name, school, board, grade, and a **username and
  password** for each child. A parent logs in on the **"I'm a parent"** tab.
- **A child** logs in on the **"I'm a student"** tab with the username and password their parent
  made. A child needs **no email**, so a child and parent can share an address, or the child can
  have none. Email is only ever a parent's login.

What each can do:

| | Parent | Child |
|---|---|---|
| Practise chapters, see their own results | no | yes |
| See each child's progress, rounds and weak topics (read only) | yes | no |
| Add children, edit their details, change a child's username or password, remove a child | yes | no |
| Back up the database | yes | no |

- A child's login is refused by every parent page, and the other way round.
- A parent session locks after **20 minutes without use**. Changing a child's login asks the
  parent to type **their own password** again.
- **Forgot password?** For a parent, the login page emails a code to choose a new one. A child who
  forgets asks a parent, who sets a new one from the child's page.
- Wrong passwords lock that login for a minute after 5 tries.
- **Remove a child** (their page, **Remove child**): asks for your password and the child's first name, saves a full backup first, then deletes their login, rounds and answers. Their username becomes free again.
- **Change your email** (**Edit my name**, then **Change email**): asks for the new address and your password, sends a code to the **new** address, and the old email keeps working until it's typed. Afterwards your other devices are logged out and the old address gets a notice.
- Each child sees only chapters for their own grade, and only their own rounds.
- If email isn't working, set a password directly from the `desktop` folder:
  ```bash
  .venv/bin/python -m owlmate_local reset-password
  ```
- Rounds played before accounts existed go to the first child who is added.

This keeps family members apart on a shared Mac. It isn't a defence against someone with full
access to the computer, who can read the database file. A parent who stays logged in and walks
away leaves their area open until it locks, so use **Log out**.

**Upgrading from the earlier version** (students who registered with their own email): the app
saves a copy of the database first (`owlmate.db.before-v4-<time>.bak`). Each such account becomes a
**parent** account (same email and password) plus a **child profile** with the same details. The
child has no username yet, so the parent opens the child's page and chooses **Set up their login**.
The parent's name is copied from the old record; fix it with **Edit my name**.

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
