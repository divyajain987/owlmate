# OwlMate blueprint: phases

Read this first. It says what OwlMate is building now, what is parked, and the rules every phase follows.

OwlMate is CBSE Grade 6 exam practice for one student (my son), run at home.

## Decision: local-first for now

Everything runs on one Mac:

- **One Python process** (FastAPI + Uvicorn) serves the pages and the API.
- **SQLite** keeps attempts and answers in one file.
- **The question bank is JSON** in [`data/`](../../data), checked against
  [`data/schemas/question.schema.json`](../../data/schemas/question.schema.json).
- **No cloud, no network** needed to practise. Students register with their own email (confirmed
  by a 6-digit code sent through a mailbox the parent configures) and log in with email and
  password. That separates students on a shared Mac; it is not real security.

The app lives in [`desktop/`](../../desktop). See its README to run it.

**Parked, not deleted:** the cloud design (Supabase sign-in, Vercel, Railway, and the AWS deploys in
[`deploy/`](../../deploy) and [`docs/deploy-*.md`](..)). The same JSON question bank feeds both, so
moving to the cloud later is a deploy decision, not a rewrite.

## Principles

1. **Deterministic grading before AI.** If an answer can be checked by comparing it to a key (MCQ,
   true/false, later fill-in-the-blank and match), the code checks it. AI only grades what can't be
   checked this way (short, long and source-based answers).
2. **Every AI result must be measurable.** No AI grader ships until it is scored against a golden set
   in [`desktop/evals/golden/`](../../desktop/evals/golden). We compare its marks to a teacher's marks
   and record the agreement. A prompt or model change that lowers agreement doesn't ship.
3. **The question bank is the source of truth.** Questions are plain JSON files, reviewed by a person,
   in git. The app never edits them.
4. **The student's data stays on the Mac** and is easy to back up (one file).

## Phase 1: chapter practice (built, not yet run in a browser)

- **Students:** register (first and last name, email, school, board, grade, password; optional
  section, date of birth, parent's email). A 6-digit emailed code confirms the email. Log in and
  log out; forgot-password by emailed code. Rounds and progress are per student, and each student
  sees only their grade's chapters.
- Pick a subject and chapter; practise its **MCQ and true/false** questions.
- Feedback after each answer: right or wrong, the correct answer, and the explanation.
- **Results screen** at the end: score, and each question with your answer.
- **Retry wrong**: a new round with only the questions you got wrong.
- **Progress page**: per chapter, rounds played, best and latest score, questions mastered, and weak
  sub-topics.
- **Backup**: download a copy of the SQLite file; backups are also kept in `desktop/var/backups/`.
- Short, long and source-based questions are loaded and counted but not offered yet (Phase 3).

**Done when:** it runs on the Mac, my son can register and confirm his email, log in, finish a chapter round, see results, retry wrong
answers, and the progress page shows the rounds.

## Phase 2: more content

- Add chapters as JSON for Social Science, Science, Maths and English (`data/grade6/<subject>/chNN.json`).
- Add **Sanskrit** papers as JSON (`subject: "sanskrit"`; Devanagari text in `stem`/`options`).
- Add deterministic types: `fill_blank` (normalised text match) and `match`.
- `python -m owlmate_local check` validates every file against the schema before it's used.

**Done when:** each new file passes the check and shows up in the app with no code change.

## Phase 3: AI grading for written answers

- Grade `short`, `long` and `source_based` answers against each question's `marking_rubric`, with
  partial marks and a reason per rubric point.
- **Claude API first**; **Ollama optional** for offline use, behind the same grader interface.
- Before shipping, build golden sets in `desktop/evals/golden/`: real answers with a teacher's marks
  per rubric point. An eval script reports agreement for each grader and prompt version.
- The student always sees the AI's marks as "suggested". The parent can override them.

**Done when:** the grader meets the agreement bar set on the golden set, and that number is recorded.

## Later (parked)

Cumulative tests and paper generator, parent dashboard, handwritten upload, oral-exam mode, and
moving to the cloud for more than one login.
