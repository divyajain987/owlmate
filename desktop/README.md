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

## Students

The first time, register a student: first name, last name, school, board (CBSE, ICSE, State
board or Other) and grade, plus optional section, date of birth and parent's email, and a
4-digit PIN. After that the app opens on **Who's practising?**: pick a name and type the PIN.
Each student has their own rounds and progress, and sees only their own grade's chapters.

The PIN keeps siblings out of each other's progress; it isn't real security (anyone using this
Mac can read the database file). Nothing is sent anywhere.

Forgot a PIN? From the `desktop` folder:

```bash
.venv/bin/python -m owlmate_local reset-pin
```

Rounds played before registration existed are given to the first student who registers.

## Where things are

| What | Where |
|---|---|
| Questions | `data/grade<N>/<subject>/chNN.json`, checked against `data/schemas/question.schema.json` |
| Students and progress | `desktop/var/owlmate.db` (SQLite, not in git) |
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
