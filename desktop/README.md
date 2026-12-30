# OwlMate on this Mac (local-first)

Chapter practice for CBSE Grade 6, running entirely on one Mac: one Python process, SQLite,
and the JSON question bank in [`../data`](../data). Parents and children each log in; no internet is
needed except for the sign-in emails.
The plan and the rules are in [docs/blueprint/phases.md](../docs/blueprint/phases.md).

## Run it

```bash
cd desktop
./start.sh
```

The first time, this sets up Python and **builds the screens** (needs [Node](https://nodejs.org) 22 or
newer, only for that step; it takes a minute). After that it just starts. It opens
<http://127.0.0.1:8765/> in your browser. Press Ctrl+C in the terminal to stop. It only listens on
this Mac (127.0.0.1), not the home network.

Doing it by hand instead:

```bash
cd desktop
python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt   # once
(cd ui && npm install && npm run build)                                  # once, and after changing screens
.venv/bin/python -m owlmate_local
```

## The screens

The screens are a [Next.js](https://nextjs.org) + Tailwind app in [`ui/`](ui). `npm run build` turns
it into plain static files in `ui/out/`, which the Python app serves, so OwlMate is still **one
process**: Node is only needed to build the screens, never to run them.

- **Student:** Practice, Progress, plus *Written answers*, *Study plan* and *Ask Maa* as "Soon"
  placeholders.
  - **Practice** is two steps: pick a subject, then tick one or more topics (chapters) of it. A pasted
    or uploaded list of test topics is matched to chapters (no AI) and the student confirms. Difficulty
    is Any (the default, shown in random order), Easy, Medium or Hard, and a round can be 5 to 50
    questions or all of them.
  - Every question has emoji marks (important, revisit, favourite, don't know, not in syllabus,
    incorrect). "Incorrect" opens a box to say what is wrong; the report goes to the owner's
    *Student reports* page.
  - **Progress** has a tab for each subject and an overall tab: score by chapter, score over time,
    topic mastery and activity for that subject.
- **Study plan** (parent and student): the academic calendar. A parent adds exams, holidays and other dates
  (click a day, or use the date picker), says which chapters an exam covers, or uploads a calendar as
  CSV. Students see the same calendar read only. See "Reminders" below.
- **Parent:** My family (each child's latest score, activity and weak topics), each child's full
  progress and review of any round, add/edit/remove a child, set their login, Account (name and
  login email), plus *Papers*, *Study plans* and *Answer sheets* as "Soon" placeholders.
- A "Soon" page says what the feature will do and which phase it belongs to. It switches on when its
  backend is built.

**Working on the screens:** start the Python app (`.venv/bin/python -m owlmate_local --no-open`), then
in another terminal `cd ui && npm run dev` and open <http://localhost:3000>. Changes show instantly and
`/api` calls go to the Python app. Run `npm run build` when you're done so the Python app serves the
new version. `npm run typecheck` checks the types.

Node 22.6 needs a flag that the npm scripts already set; Node 22.12 or newer doesn't.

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

## Reminders

Exams in the Study plan calendar trigger reminders, for the parent and the child:

- **When:** 7 days, 3 days, 1 day and on the morning of an exam. Within 14 days of an exam, if the
  student has tried less of the exam's questions than expected by then (30% at 14 days, rising to 80% on
  the day) or has not practised those topics for 3 days, an extra "needs more practice" reminder, at most
  every 2 days. A student who has tried 80% and got 70% right is left alone.
- **Where:** inside the app when a parent or child logs in (always); by email to the parent (on by
  default); by WhatsApp to the parent (off until set up). A child has no email or phone of their own, so
  their reminders are in the app only.
- **The syllabus:** when adding an exam, a parent can paste or upload its syllabus (a text file, or a PDF
  that has real text; photos and scans can't be read yet). The chapters it names are matched without AI
  and the parent confirms them. Reminders then list each chapter as *not started*, *needs work* (under
  60% right after at least 3 tried), *still to finish* or *done and going well*, and a weak or untouched
  chapter close to the exam is enough to send a "needs more practice" reminder. The same breakdown is on
  the exam's "How prepared are they?" button (parents) and "How ready am I?" (students).
- **Snooze or turn off:** every email and WhatsApp message has a link, and the same choice is in the app.
  Snoozing (1 day, 3 days, a week) or turning off covers the app, email and WhatsApp for that exam, for
  parent and child, until the exam is over.
- **Only while the app is running.** Reminders are checked every 30 minutes while OwlMate is open. To
  check by hand, or from a scheduled job: `python -m owlmate_local send-reminders`.
- **Settings:** the parent's Account page has the email and WhatsApp choices, the WhatsApp number and a
  "Send me a test" button.

**Links from a phone.** The link in a reminder opens a page on this app, which runs on this Mac. By
default it uses `http://127.0.0.1:8765`, which only opens on this computer. To open it from a phone on the
same Wi-Fi: set `OWLMATE_PUBLIC_URL` in `config.env` to this Mac's address (for example
`http://192.168.1.20:8765`) and start with `--host 0.0.0.0`. That lets **anyone on the network** open
OwlMate over plain http, so only do it on a network you trust. The links are signed and only snooze or
turn off one exam's reminders; they can't log anyone in. A tunnel or the cloud version would be safer.

**WhatsApp.** Uses a Twilio account (`OWLMATE_TWILIO_SID`, `OWLMATE_TWILIO_TOKEN`,
`OWLMATE_TWILIO_WHATSAPP_FROM` in `config.env`). Twilio's sandbox is free for testing: each parent first
sends its join phrase from their phone. A real sender needs a WhatsApp Business setup and approved message
templates, and costs money per message. This is written and tested with a stand-in, **not tried against a
real Twilio account**. A parent's phone number is sent to Twilio only if WhatsApp is on and configured.

## When a student reports a question

A student can mark a question as **incorrect** (with words) or **not in the syllabus**. The report goes to
the owner with what they need to judge it: the student's grade, section, school and board, the question's
subject, chapter, topic and level, what the student had chosen to practise (topics, difficulty, how many),
their answer, any upcoming exam syllabus that covers the chapter, and what they wrote.

- **The owner is told** by the bell beside their name and by email (at most 5 emails an hour; reports that
  wait are counted in the next one). A student gets "Your report was sent" in their own bell.
- **The owner decides** on **Student reports**. *Accept* takes the question out of practice for everyone,
  until its text is edited (it comes back by itself) or the owner clicks "Put the question back in
  practice". Other students' open reports of the same kind on that question are closed with it. *Reject*
  keeps the question. Either way the student is told, with the owner's note.
- A parent never sees these reports; they are between the student and the owner.

## Parents adding to the content library

A parent can add learning material to the content library: previous-year papers, worksheets, books as PDFs
and notes, as files or as pictures taken with the camera. It is switched off for a parent until two things happen:

1. **The parent agrees.** On **Content library** (the parent's menu) they read what OwlMate may do with what they share (add new
   questions to the question bank, and learn how questions are worded, how hard they are and how they are
   marked, so it can make more questions and sample papers) and tick two boxes. The app saves their answer,
   the date, the version and the exact wording, and every later step (approved, withdrawn, agreed again).
2. **The owner approves.** On **Library access** the owner sees each request with the saved wording and
   approves it, declines it, or stops sharing later. A parent can withdraw their consent at any time.

If the wording changes (`owlmate_local/consent.py`, the `VERSION` line), parents who agreed to the old
wording are asked again before they can share more.

Several files can be chosen at once (each becomes its own item, or tick "pages of one paper" to keep them
together), and a **zip** of files can be uploaded: every PDF, PNG, JPG or text file inside is added on its own,
up to 200 files. Nothing in a zip is unpacked by its own path, so folder tricks do nothing, and files that
can't be added (other types, password-protected, duplicates, too big) are listed with the reason.

Uploads (parents' and the owner's) take the grade and subject, and for a paper or worksheet its year, exam,
school, total marks and whether answers are included. A parent's files are visible only to the owner and
are kept in `desktop/var/library`, which is never uploaded to GitHub. Photos need OCR before they can be
read by the app's own text step, so they are marked "needs OCR"; the AI below reads the pages by looking at them.
**Making new questions and sample papers in the style of the papers is not built yet.**

## Add to knowledge base (reading papers with the AI)

Every item in the owner's **Content library** has an **Add to knowledge base** button. It sends the file's pages to
Anthropic's Claude, which writes down each question (type, options, answer, marks, difficulty with a reason,
thinking level, chapter) and how the paper is set out and marked. For a book or notes it drafts new practice
questions instead. Pictures of one paper photographed in parts are read together.

1. **Set your key once.** Get a key at console.anthropic.com and add `OWLMATE_ANTHROPIC_KEY=...` to
   `desktop/config.env` (see `config.example.env`), then restart. The key stays on this Mac and is only sent to Anthropic.
   Each run is limited to 40 pages (`OWLMATE_AI_MAX_PAGES`), and the screen shows the tokens it used.
2. **Press the button.** Confirm that the pages will be sent over the internet. A parent's file can be sent only if that
   parent agreed to AI reading in the current wording of the Content library agreement.
3. **Review.** What was found waits on **Knowledge base**. Fix what is wrong, then approve or reject each question.
   Questions marked "answer worked out by the AI" or "needs a picture" need a careful look. Approved questions
   go into the question bank, in `desktop/var/knowledge` (never in git).
4. **Measure.** Mark a few papers by hand and run `python -m owlmate_local eval-extract` after any change to the model or
   the prompt; see `evals/golden/README.md`.

**Without pressing the button.** A new question paper or worksheet that has a grade and a subject is read by itself a
minute after it is added (`OWLMATE_AUTO_READ=0` in `config.env` switches this off, `OWLMATE_AUTO_READ_DELAY` changes the
minute). It happens for your uploads and for a parent who agreed to AI reading, and never for a parent who withdrew. The
board is the one you choose in the form, or the board of that parent's children in that grade when they all follow one.
Its questions wait on **Knowledge base** like any other. Once you approve them, every student of that board gets them in
Practice, not only the uploader's child. Books and notes still need the button.

**Practice by board and kind.** Every question has a board (CBSE when none is written) and a student only gets the
questions of their own board. In Practice a student picks the subject, topics, difficulty (Any by default) and kind:
Objective (multiple choice and true/false), Short answer (written questions worth 1 or 2 marks), Long answer (long questions, and every written question worth 3 marks or more) or All.
For short and long answers the student writes, sees the model answer and the marking points, and marks themself in
halves; the app does not mark written answers itself (that is Phase 3).

The AI can misread print, make up an answer when the paper has none, or pick the wrong chapter. That is why nothing
goes live without you, and why the answers it worked out itself are flagged.

The camera needs a secure page: `http://127.0.0.1` and `localhost` count, a plain `http://192.168...`
address does not. In that case the buttons use the phone's or computer's own camera app instead.

## Rewards

Students earn **stars**, and a parent sets **treats** to spend them on. Nothing is paid for answering a single
question, so there is nothing to gain from guessing or clicking through:

- **Tests:** a finished test of 5 or more questions earns 1 star for 85% or more, 2 stars for 95% or more, and 3 stars for
  100%. Unanswered questions count as not right. A round that only retries earlier mistakes earns no stars. Test stars
  stop at 12 a day.
- **Streaks:** practising on days in a row earns 3 days +5, 7 days +10, 14 days +20, 30 days +40 stars.
- **Badges:** each new badge (10 of them) earns 5 stars.
- **Helping fix questions:** each report about a wrong or out-of-syllabus question that the app owner accepts earns 2 stars
  (the student is told in their bell).
- **Levels** (Egg, Owlet, Fledgling, Night owl, Wise owl, Great horned owl) follow all the stars ever earned, so spending
  stars on a treat never lowers a level.

A parent adds treats on their **Rewards** page (for one child or all), sees what each child has, and presses **Given**
once they have given the treat; only then are the stars spent. A child's request holds those stars until the parent
decides. When a child asks, the parent gets a message in their bell and an email (unless they turned email reminders off).
The star amounts are constants at the top of `owlmate_local/rewards.py`.

## Practice Test Generator (in Study plan)

On a parent's **Study plan** page, the **Practice Test Generator** tab makes a practice test from the question bank for one
child (so it follows their grade and board), shows it, and downloads it as a PDF, with or without the **answer key and
marking scheme**.

1. **What should it cover?** Tick chapters, or choose an **exam from the academic calendar** that has a syllabus attached
   (its chapters are ticked), or **upload or paste a syllabus** there (a text file, or a PDF with real text). The chapters it
   names are ticked and you can change them.
2. **How should it be set out?** Choose the sections yourself (how many **objective**, **short answer** and **long answer**
   questions, and the marks each; a written question worth 3 marks or more counts as long), or **upload an old paper** and
   copy its pattern. A paper with text is read on this computer. A scan or photo needs Claude (and the API key): the page asks
   you to tick that the pages may be sent to Anthropic; they are not kept. The total marks and the split are filled into the
   table, and you can change them. If the questions found are worth different marks, the page says the test misses the old
   paper's total.
   The sections can be changed freely: add, remove and reorder them, give each its own heading, and repeat a kind. Besides
   objective, short and long questions from the bank there are: **Reading: unseen passage** and **Writing** (letter, story,
   notice, paragraph, dialogue) for English, Hindi and Sanskrit; **Map work** for Social Science; **Diagrams** for Science;
   and **Your own questions** that you type, for any subject. These tasks are written by hand for Grade 6 (a small library in
   `owlmate_local/paper_library.py`), with marking points in the answer key. Map work and diagrams follow the chosen chapters.
3. Set the mix of easy, medium and hard (40:40:20 by default), add a heading and instructions if you like, and make the test.

Questions are picked so that nothing repeats inside a test, the chosen chapters are spread evenly, and a later test for the
same child avoids questions from their earlier tests (reusing some, and saying so, only when there are not enough new ones).
If there are too few questions of a kind, the page says how many it could find.

**Give the test to a child.** On a test's preview, choose one or more children, the date and time to finish by, and an
optional note. The child sees the test on their **Study plan** page with a PDF (never the answer key) and an **I've finished
it** button, and gets an alert in their bell now, again when under a day is left, and again when it is overdue. You are told in
your bell (and by email, if you have email reminders on) when it is overdue, and in your bell when it is done. The times are the
local time of this computer. Taking the test on the screen is not built.

**Handing in handwritten answers, and marking them.** The child does the test on paper, then presses **Hand in my answers** on
their Study plan page and adds photos (on a phone this opens the camera) or PDFs. That opens the test on the **Answer Key** tab, with
its answer key as a PDF; before that the key is refused. You are told in your bell. On **Given to children**, press **Mark this
test**: you see the pages, can **Show the answer key**, and enter the marks for each question (in halves, up to what it is worth).
**Save draft** keeps what you have; **Finish marking** needs every question and tells the child. You can change the marks later.
You can also add the child's pages yourself, or mark with no pages. A marked test counts in the progress report (strengths
under **Going well**, weaknesses under **Needs more practice**) for its question-bank questions. A marked sheet can be uploaded
only after you tick that OwlMate may learn from it; it is kept in `desktop/var/submissions` (not in git) for the later AI
marking, which is not built.

**Stars and mastery for a marked test.** Finishing the marks pays the child stars by the share of the marks they earned (85%
one star, 95% two, 100% three), once per test, with the same daily cap as other tests. A question that is not from the question
bank (one you typed, or a passage, writing, map or diagram question) always counts in the score. To count it in topic mastery
too, pick a chapter under **Counts towards** while marking; map and diagram questions already know theirs.

Hindi and Sanskrit print correctly (the PDF library shapes Devanagari). The text font is a system font: Arial Unicode on a
Mac. On another computer set `OWLMATE_PDF_FONT` in `config.env` to a `.ttf` file that covers your languages. New packages:
`pip install -r requirements.txt` (adds `fpdf2` and `uharfbuzz`). Word (.docx) output is not built yet.

## Finding chapters from a syllabus

A pasted or uploaded syllabus is matched to chapters by their words (no AI), in three places: an exam's syllabus in the
calendar, the Practice Test Generator, and a student's list of topics for a test. It only suggests: you confirm.

- Choose the **subject** when you can. Chapter numbers ("chapters 1 to 5", "पाठ 1 से 5") mean a different chapter in each
  subject, so they are only used for a chosen subject; with none the page asks you to choose one.
- With no subject chosen, the clearly best subject is used. Hindi and Sanskrit share a script and some chapter names (grammar):
  when they fit equally, nothing is guessed and you are asked which one.
- To check it after a change: `python evals/matching/run.py` (from `desktop/`) matches chapter titles, titles with extra words,
  sub-topics and three-title syllabi from the real question bank and reports how many were found, and whether a chapter of
  another subject came with them.

## Accounts: the owner, parents and children

There are three kinds of login, and they are kept apart:

- **The owner** (admin) runs OwlMate on this computer. The owner reviews drafted questions and adds
  books, question papers and links to the content library. There is **no sign-up** for the owner: the
  account is made once, at the terminal, so only whoever controls this Mac can become the owner.
  See [The owner](#the-owner-and-the-content-library) below.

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
| Review drafted questions; manage the content library; make and download backups | **owner only** | no |

- A child's login is refused by every parent page, and the other way round.
- A parent session locks after **20 minutes without use**. Changing a child's login asks the
  parent to type **their own password** again.
- **Forgot password?** For a parent, the login page emails a code to choose a new one. A child who
  forgets asks a parent, who sets a new one from the child's page.
- Wrong passwords lock that login for a minute after 5 tries.
- **Remove a child** (their page, **Remove child**): asks for your password and the child's first name, saves a full backup first (the owner can download it), then deletes their login, rounds and answers. Their username becomes free again.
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
| Backups | `desktop/var/backups/`, made by the owner (Overview page); copy them somewhere safe |
| Screens | `desktop/ui/` (Next.js source) built into `desktop/ui/out/` (not in git) |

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

### Drafted questions and the owner's review

A question with `"source": "pending_review"` is a **draft** (for example, written by AI). Children
**cannot see it** until the **owner** approves it: log in at **Owner login** and open **Review
questions**. Parents can't see or approve drafts. Each question is shown with its correct answer and
explanation; the owner **Approves** or **Rejects** it, or approves the rest of a chapter at once after
reading them.

- An approval is saved in the database together with a fingerprint of the exact question. **If you
  later change the question's text or answer in the JSON file, the approval stops counting** and the
  question goes back to "to review", so a corrected question is always looked at again.
- The app never edits the JSON files. To fix a question, edit its file and run `check`; then reload.
- Rejected questions stay hidden. Chapters where nothing is approved yet don't appear for children.
- **Mark all as reviewed:** the owner's Overview page has a button for approving every undecided
  question at once (or, in a terminal, `.venv/bin/python -m owlmate_local approve-all`, which asks you
  to type `APPROVE ALL`). Rejected questions stay rejected. These are recorded as **bulk approvals**,
  not reading: each one is flagged "Approved in bulk, not read", chapters show how many there are, and
  a chapter's **Approved, not read** tab lists them, with an **I've read this** button, so they can be
  checked later. Any of them can be undone.
- Curated questions (`"source": "curated"`) need no review.
- The first drafts are listed in [`data/grade6/DRAFTS.md`](../data/grade6/DRAFTS.md), with what to
  check in each subject.

## The owner and the content library

**Make the owner account** (once, in a terminal on this Mac; the password is typed hidden):

```bash
cd desktop
.venv/bin/python -m owlmate_local create-admin
```

Then open the app, click **Owner login** at the bottom of the login page, and log in. The owner area
locks after 20 minutes without use, and no parent or child can open it. If you forget the password:
`.venv/bin/python -m owlmate_local reset-password` and choose the owner (`a1`).

The **Content library** keeps the material used to improve the questions:

- **Upload** a textbook, question paper, worksheet or notes: a PDF, a PNG or JPG picture, or plain text,
  up to 60 MB. The app checks what the file really is (not its name), and refuses anything else.
  Optionally say which subject, grade and chapter it belongs to.
- **PDFs are read:** their text is extracted and counted. A scanned PDF (pictures of pages) or a photo
  is marked **needs OCR**, because its words can't be used until they are read from the picture.
- **Save a link** to a website. Links are only saved: the app never opens or downloads them.
- Files are stored in `desktop/var/library/`, which is **not in git**. Textbooks are copyrighted and
  this repository is public, so they stay on this computer. Deleting an item removes its file too.
- This is the storage and checking step. Turning uploaded material into new questions is a later step.

## Tests

```bash
.venv/bin/python -m pytest
```
