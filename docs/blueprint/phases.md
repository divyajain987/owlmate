# OwlMate: plan and progress

The single plan for OwlMate: what it is, the rules every phase follows, the six phases, and the
status of every feature. It merges the original architecture blueprint (six phases, cloud-first)
with the local-first decision made since. **Last updated: 2026-12-24.**

OwlMate is CBSE Grade 6 exam practice for one student at home, designed to grow to other grades,
subjects and families.

## Decision: local-first for now

Everything runs on one Mac:

- **One Python process** (FastAPI + Uvicorn) serves the pages and the API.
- **SQLite** keeps students, attempts and answers in one file.
- **The question bank is JSON** in [`data/`](../../data), checked against
  [`data/schemas/question.schema.json`](../../data/schemas/question.schema.json).
- **No cloud and no network** are needed to practise. **Parents** register with their own email
  (confirmed by a 6-digit code sent through a mailbox the parent configures) and add their
  **children**, who log in with a username and password the parent creates, so a child needs no
  email. Parent and child sessions are separate: a child can't open the parent area. That separates
  family members on a shared Mac; it is not real security.

The app lives in [`desktop/`](../../desktop). See its README to run it.

**Parked, not deleted:** the cloud design (Supabase sign-in, Vercel, Railway, and the AWS deploys in
[`deploy/`](../../deploy) and [`docs/deploy-*.md`](..)), kept in separate service repos (web,
gateway, data, ai, db, qbank). The same JSON question bank feeds both, so moving to the cloud later
is a deploy decision, not a rewrite.

## Principles

1. **Deterministic grading before AI.** If an answer can be checked against a key (MCQ, true/false,
   later fill-in-the-blank and match), the code checks it. AI only grades what can't be checked
   this way (short, long and source-based answers). The app must stay fully useful without any
   LLM access.
2. **Every AI result must be measurable.** No AI grader ships until it is scored against a golden
   set in [`desktop/evals/golden/`](../../desktop/evals/golden): its marks compared with a
   teacher's marks, with the agreement recorded. A prompt or model change that lowers agreement
   doesn't ship.
3. **The question bank is the source of truth.** Questions are plain JSON files, reviewed by a
   person, in git. The app never edits them. Feedback raises a flag; a human decides.
4. **The student's data stays on the Mac** and is easy to back up (one file).

## How to read the status

**Status:** ✅ done and tested · 🟡 partly done, or built but not proven · ⬜ not started · ⏸ replaced by a different approach

**Where:**
- **Local** is the app in `desktop/` (PR #4). It has been run in a browser and has 112 automated tests.
- **Cloud** is the separate service repos. They were built earlier and have not been run end to end
  against real AWS. Their status comes from the routes and tables that exist in code, not from a
  fresh test.

| Phase | Weeks | Goal | Progress |
|---|---|---|---|
| [1](#phase-1-foundation-question-bank-and-mcq-practice) | 1–3 | Question bank and MCQ practice | ✅ on the Mac; one chapter of content |
| [2](#phase-2-more-content-progress-dashboard-and-paper-generator) | 4–6 | More content, progress dashboard, paper generator, parent view | 🟡 progress page only |
| [3](#phase-3-ai-layer) | 7–10 | AI grading, weakness diagnosis, study plan, textbook RAG | 🟡 cloud service exists, unmeasured |
| [4](#phase-4-multimodal-ingest-and-growing-question-bank) | 11–14 | Upload and OCR ingest, AI question generation, admin review | ⬜ |
| [5](#phase-5-feedback-loop) | 15–18 | Feedback loop and self-improving question bank | ⬜ |
| [6](#phase-6-multi-grade-open-source-schools) | Month 5+ | More grades, open source, schools, payments | ⬜ |
| [Extras](#extras) | | "Maa" oral-exam bot, handwritten answer-sheet marking | ⬜ |

## Phase 1: Foundation (question bank and MCQ practice)

A parent registers and confirms their email, adds children, and each child logs in and practises a
chapter's MCQ and true/false questions with instant feedback, sees results, retries wrong answers,
and sees their progress. The parent sees each child's progress. The owner makes backups with one click.

**Done when:** it runs on the Mac and a parent can register, confirm their email and add a child; the
child can log in, finish a chapter round, see results, retry wrong answers, and see the round on
the progress page; and the parent can see it too. *Met, with one chapter of content.*

| Feature | Status | Where | Notes |
|---|---|---|---|
| Repo structure | ✅ | Both | Split into 6 service repos plus this one, instead of one monorepo |
| Question schema and validator | ✅ | Both | `python -m owlmate_local check` validates every file and the answer keys |
| Question bank in JSON | 🟡 | Local | One chapter only (Social Science Ch 8, 13 questions; 7 playable now) |
| Parent registration | ✅ | Local | First and last name, email, password |
| Email confirmation | ✅ | Local | 6-digit code, 15 minutes, 5 tries; confirmed on real Gmail |
| Parent login, log out, forgot password | ✅ | Local | Email and password; lockout after 5 wrong tries. Google login ⬜ |
| Several children per parent | ✅ | Local | Each child: name, school, board, grade, optional section and date of birth |
| Child login (no email needed) | ✅ | Local | Username and password set by the parent; parent can reset them |
| Parent area walled off from children | ✅ | Local | Separate session types; child sessions get "403" on every parent page; parent locks after 20 idle minutes |
| Remove a child | ✅ | Local | Needs the parent's password and the child's name; backup first |
| Change parent email | ✅ | Local | Code to the new address; old address notified; other devices logged out. Deleting a whole parent account ⬜ |
| Supabase auth | 🟡 | Cloud | Gateway verifies Supabase tokens; no live project confirmed |
| Pick chapter, take MCQ quiz, see score | ✅ | Local | MCQ and true/false, instant feedback and explanation, results screen, Retry wrong |
| Next.js + Tailwind screens for the local app | ✅ | Local | Built to static files and served by the Python app (still one process); student, parent and login screens, with "Soon" placeholders for unbuilt features |
| Same, as a Next.js app (cloud) | 🟡 | Cloud | `/practice` page exists, ran locally earlier |
| Attempt logging | ✅ | Local | SQLite, per student |
| Attempt logging in the cloud DB | 🟡 | Cloud | `POST /attempts` and an attempts table exist |
| Backup and restore | ✅ | Local | One SQLite file; the app owner makes and downloads backups (they hold every family's accounts) |
| Deploy to Vercel and Railway | ⏸ | Cloud | Replaced by AWS scripts (written, never run on real AWS). Parked for local-first |

## Phase 2: More content, progress dashboard and paper generator

- Add chapters as JSON for Social Science, Science, Maths and English
  (`data/grade6/<subject>/chNN.json`), and **Sanskrit** papers (`subject: "sanskrit"`, Devanagari
  text in `stem` and `options`).
- Add the deterministic question types `fill_blank` (normalised text match) and `match`.
- Per-topic mastery scores, a chapter chart, a paper generator that matches the school's format,
  and a parent view of a child's progress.

**Done when:** each new chapter file passes `check` and appears in the app with no code change; a
paper can be generated for chosen chapters and downloaded.

| Feature | Status | Where | Notes |
|---|---|---|---|
| More chapters, all subjects | 🟡 | Local | **472 drafted questions in 59 chapters** (Maths 10, Science 12, Social Science 13 more, English 8, Hindi 8, Sanskrit 8), all hidden until the app owner approves them. See `data/grade6/DRAFTS.md` |
| Sanskrit papers | 🟡 | Local | Eight basics chapters drafted (alphabet, numbers, pronouns, verbs, cases, vocabulary, gender and number, question words). Real school papers ⬜ |
| `fill_blank` and `match` question types | ⬜ | Local | Deterministic grading, no AI |
| Mastery scores | 🟡 | Local | "Mastered" = latest answer was right. Not yet a 0–100% score per sub-topic |
| Mastery scores in the cloud DB | 🟡 | Cloud | `mastery_scores` table and a `/mastery` route exist |
| Weak-topic list | ✅ | Local | Sub-topics under 60% |
| Charts: score by chapter, score over time, topic mastery heat map, 4-week activity | ✅ | Local | Student and parent views, from the data already stored |
| Paper generator (Word/PDF) | ⬜ | | The paper-builder code isn't ported. A "Soon" screen for parents exists |
| Parent account linking and view | ✅ | Local | Parent adds several children and sees each one's progress, rounds and weak topics (read only). Notifications and a parent dashboard with charts ⬜ |

## Phase 3: AI layer

- Grade `short`, `long` and `source_based` answers against each question's `marking_rubric`, with
  partial marks and a reason per rubric point.
- **Claude API first**; **Ollama optional** for offline use, behind the same grader interface.
- Before shipping, build golden sets in `desktop/evals/golden/`: real answers (names removed) with a
  teacher's marks per rubric point. An eval script reports agreement for each grader and prompt
  version.
- The student sees AI marks as "suggested"; a parent can override them.
- Then: weakness diagnosis with reading suggestions, a study plan from an exam date, and textbook
  retrieval (NCERT chunks plus embeddings).

**Done when:** the grader meets the agreement bar set on the golden set, and that number is recorded.

| Feature | Status | Where | Notes |
|---|---|---|---|
| Evaluation and generation service | 🟡 | Cloud | `/v1/evaluate` and `/v1/generate` exist. Never measured against golden sets |
| Written-answer practice with AI grading | ⬜ | Local | 6 written questions are loaded and counted, not offered. A "Soon" screen exists |
| Golden sets (teacher-marked answers) | ⬜ | Local | Only the planned format is written down (`desktop/evals/golden/README.md`) |
| Eval script and agreement bar | ⬜ | Local | |
| Weakness diagnosis: rule part | ✅ | Local | |
| Weakness diagnosis: AI explanation and reading suggestions | ⬜ | | |
| NCERT scraper | ⬜ | | |
| Textbook chunking and embeddings | ⬜ | | |
| Study plan generator | ⬜ | | Cloud table exists, no code. "Soon" screens exist for students and parents |

## Phase 4: Multimodal ingest and growing question bank

| Feature | Status | Where | Notes |
|---|---|---|---|
| PDF upload | ✅ | Local | In the owner's content library; text is extracted from digital PDFs |
| Camera capture and OCR for scanned pages and photos | ⬜ | | Scanned files are stored and marked "needs OCR" |
| QR scan | ⬜ | | |
| Topic weightage settings | ⬜ | | |
| AI question generation | 🟡 | Cloud | `/v1/generate` and an admin route exist; no quality filter |
| Owner review of drafted questions | ✅ | Local | The app owner approves or rejects each question, a whole chapter, or everything at once ("mark all as reviewed"); bulk approvals are flagged as not read and can be re-read later. An approval is tied to the exact question text. Parents can't see or approve drafts. No in-app editing yet |
| App owner (admin) role | ✅ | Local | Separate login, created only at the terminal (`create-admin`); locks after 20 idle minutes; refused by every parent and child page, and the other way round |
| Content library | ✅ | Local | The owner uploads books, question papers, worksheets and notes (PDF, PNG, JPG or text, up to 60 MB, type checked from the file itself) and saves links. Kept on this computer, not in git. PDF text is extracted. Turning sources into questions ⬜ |
| Question states (pending, reviewed, live, featured, under review, retired) | 🟡 | Local | `pending_review` then approved or rejected is built; featured, under review and retired are not |

AI-written questions never reach students until a person approves them.

## Phase 5: Feedback loop

| Feature | Status | Where |
|---|---|---|
| "Unclear / wrong answer / helpful" buttons | ⬜ | |
| Parent override of AI marks | ⬜ | |
| Nightly question quality scoring and quarantine | ⬜ | |
| Prompt versioning | ⬜ | |
| Weekly prompt review report | ⬜ | |
| Offline MCQ cache | ⬜ | |

## Phase 6: Multi-grade, open source, schools

| Feature | Status | Where | Notes |
|---|---|---|---|
| More grades | 🟡 | Local | Groundwork done: each student sees only their grade. No Grade 7 content |
| Open-source basics | 🟡 | Repo | MIT licence, CC BY-SA data licence and CONTRIBUTING exist |
| Notifications | ⬜ | | |
| School admin and class analytics | ⬜ | | |
| Payments | ⬜ | | |

## Extras

| Feature | Status | Notes |
|---|---|---|
| "Maa is testing me" oral bot | ⬜ | Cloud has a `bot_sessions` table only. A "Soon" screen ("Ask Maa") exists |
| Handwritten answer-sheet marking | ⬜ | Cloud has the tables only. A "Soon" screen for parents exists |

## Built beyond the original blueprint

| Feature | Status |
|---|---|
| Backup and restore of progress | ✅ |
| Safe database upgrades, with an automatic backup first | ✅ |
| AWS deploy and teardown scripts, with skills | 🟡 (never run on real AWS) |

## Open points

- **Biggest Phase 1 gap:** only one chapter of content exists. More chapters, including Sanskrit,
  would make the biggest practical difference.
- **Next up:** Phase 2 content, since it needs no new code for plain MCQ and true/false chapters.
