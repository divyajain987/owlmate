# OwlMate: plan and progress

The single plan for OwlMate: what it is, the rules every phase follows, the six phases, and the
status of every feature. It merges the original architecture blueprint (six phases, cloud-first)
with the local-first decision made since. **Last updated: 2026-12-27.**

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
- **Local** is the app in `desktop/` (PR #4). It has been run in a browser and has 352 automated tests.
- **Cloud** is the separate service repos. They were built earlier and have not been run end to end
  against real AWS. Their status comes from the routes and tables that exist in code, not from a
  fresh test.

| Phase | Weeks | Goal | Progress |
|---|---|---|---|
| [1](#phase-1-foundation-question-bank-and-mcq-practice) | 1–3 | Question bank and MCQ practice | ✅ on the Mac; all six subjects drafted, awaiting your review |
| [2](#phase-2-more-content-progress-dashboard-and-paper-generator) | 4–6 | More content, progress dashboard, paper generator, parent view | 🟡 charts, mastery and parent view done; paper generator (PDF) built, Word and two question types ⬜ |
| [3](#phase-3-ai-layer) | 7–10 | AI grading, weakness diagnosis, study plan, textbook RAG | 🟡 cloud service exists, unmeasured |
| [4](#phase-4-multimodal-ingest-and-growing-question-bank) | 11–14 | Upload and OCR ingest, AI question generation, admin review | 🟡 built; not yet run on a real paper |
| [5](#phase-5-feedback-loop) | 15–18 | Feedback loop and self-improving question bank | ⬜ |
| [6](#phase-6-multi-grade-open-source-schools) | Month 5+ | More grades, open source, schools, payments | ⬜ |
| [Extras](#extras) | | "Maa" oral-exam bot, handwritten answer-sheet marking | ⬜ |

## Critical gaps, as of 30 December 2026

What is built and working: a local app with parent, child and owner screens, practice with filters, progress, calendar and reminders, rewards, the Practice Test Generator (PDF, assignable), hand marking, the content library, and **7,299 questions in 126 chapters** (Maths 874, Science 1,276, Social Science 762, English 1,155, Hindi 1,224, Sanskrit 2,008). 231 new Hindi questions were approved on 31 December. The 900 new English questions were approved on 30 December.

What is **missing or unproven**, most important first:

1. **The question generator (row 33) is not built.** This is what grows the bank from thousands to tens of thousands. Today every new question is written by hand in a session.
2. **No Claude API key is set.** Until it is, nothing AI runs: reading scans in *Add to knowledge base* (rows 31 and 32, never run on a real paper), generating questions, and marking written answers.
3. **Depth is far below the goal.** About 7,000 questions against tens of thousands, roughly 15 to 60 per chapter, not hundreds (English has 1,155, 900 of them new). Maths is the only subject with a skill map (69 skills, 3,035 target questions, 0 made).
4. **Quality control is still bulk approval.** No sampled owner review with an error-rate bar, no independent solver or duplicate checks, and no questions tagged to skills or wrong-answer reasons. The answer-length pattern is much smaller after the 30 December fix (the correct option is clearly the longest, by 30% or more, in 10% of multiple-choice questions, and in 3.3% once one-word options are ignored, down from 12% and 5%), and most paper questions are medium difficulty.
5. **Written-answer marking is rough.** In Practice the app now marks written answers against the answer key (exact for short answers, rough for long ones). Practice-test papers are still marked by the parent by hand. Marking by meaning (AI) needs the golden sets (teacher-marked answers) and an agreement bar, neither started.
6. **Learning from answers is thin.** Mastery is "latest answer right", not a 0 to 100 score per sub-topic; time taken, hints and chosen option are not logged; there is no AI weakness diagnosis or day-by-day study plan (Phase 3).
7. **Reminders and notices are email and in-app only.** WhatsApp is written but untried; the snooze link works only on this Mac's network unless `OWLMATE_PUBLIC_URL` is set.
8. **Cloud and deployment are unproven.** The AWS and test-server scripts have never run; Supabase and the cloud service are unmeasured. The app is local-first for now.
9. **Account basics:** Google login and deleting a whole parent account are not built (a parent asks the owner; the privacy page says so). A feedback form and a privacy page now exist (row 71).
10. **The feedback loop (Phase 5) is not started:** automatic quality scoring, quarantine of bad questions, prompt versioning, offline cache.
11. **Not started:** Grade 7 content, Word output for papers, a child asking for their own test (row 62), school admin, payments, the oral "Maa" bot, handwritten answer-sheet marking by AI.
12. **Housekeeping:** the Social Science and Hindi paper work and this tracker are not committed yet, and the description of PR #6 does not yet mention Hindi, Social Science or the tracker changes after the last update.

## Your requests, in the order made

The running list of what the app owner has asked for, with where each stands. Every new request goes
here first. **Built** means it works and has automated tests; where it has screens, it has also been
tried in a browser.

| # | Request | Status | Notes |
|---|---|---|---|
| 1 | Parents register with email confirmation, log in and out | ✅ | Real Gmail delivery confirmed |
| 2 | Several children per parent; parent and child views kept apart; a parent and child may share an email | ✅ | Children log in with a username, not an email |
| 3 | Remove a child; change a parent's email | ✅ | |
| 4 | An owner (super admin) login for review, uploads of books, papers and links, and backups | ✅ | Created only at the terminal |
| 5 | "Mark all as reviewed" | ✅ | Bulk approvals stay flagged as not read |
| 6 | The whole interface rebuilt in Next.js and Tailwind | ✅ | Clean and neutral, with charts and "Soon" screens |
| 7 | A question bank of tens of thousands of questions, easy, medium and hard, for every topic of every subject | 🟡 | See [the question bank](#the-question-bank-request) below |
| 8 | Practice: choose a subject, then topics | ✅ | Subject cards, then topics |
| 9 | Practice: select several topics (not several subjects) | ✅ | Tick one or more topics from the subject |
| 10 | Practice: paste or upload a list of topics for a test | ✅ | Paste or upload a .txt list; matched to topics without AI; you confirm or untick. PDFs and photos ⬜ |
| 11 | Practice: difficulty Easy, Medium, Hard or Any (default); "Any" shows questions in random order | ✅ | Any is the default and shows a random order; Easy, Medium and Hard show the chosen level in book order |
| 12 | Practice: choose how many questions in a round | ✅ | 5, 10, 20, 30, 50 or All; a random sample when there are more |
| 13 | Emoji marks on each question: important, revisit, favourite, don't know, out of syllabus, incorrect | ✅ | Six emoji buttons on every question while practising and in the results review; a parent sees them read only |
| 14 | "Incorrect" opens a box for detailed feedback | ✅ | Opens a box; the report goes to the owner. Short reports are refused and a student can send at most three per question |
| 15 | The owner reads and decides on reports | ✅ | Owner's **Student reports** page: tabs To look at, Accepted, Rejected, Earlier. Superseded by requests 35 to 38 |
| 16 | Progress page by subject and overall | ✅ | Overall plus one tab per subject, with the charts and tables for that subject. The parent's view has the same tabs |
| 17 | Topic mastery by subject and overall | ✅ | Subject tab: every topic's colour. Overall tab: per subject, how many topics are strong or need practice |
| 18 | A parent uploads an academic calendar per child (exam dates, holidays) | ✅ | Upload as CSV (a spreadsheet saved as CSV, or pasted), with a preview that names each bad row; day/month/year dates. A PDF or photo of a calendar ⬜ (needs OCR) |
| 19 | An editable calendar view to build a whole academic year | ✅ | Month calendar with a date picker; click a day to add, edit or delete. Lives in **Study plan** for parents. Exams name the chapters they cover |
| 20 | Parents can enter holidays | ✅ | Holidays and other dates, for one child or every child |
| 21 | Students can view the calendar | ✅ | Read only, in the student's **Study plan** page |
| 22 | Reminders to parent and child before an exam, and when the student hasn't prepared or practised enough | 🟡 | Email ✅: 7, 3, 1 days and the day before, plus "needs practice" messages (rules in the README). WhatsApp via Twilio is written and tested with a stand-in but **not tried on a real account**. The child gets in-app reminders only: children have no email or phone |
| 23 | The same alerts shown inside the app when a parent or child logs in | ✅ | A bell beside the person's name on every page, with a count of waiting reminders. The list opens by itself once after logging in. A parent can snooze or turn off an exam's reminders from it **30 December fix:** opening or pressing "Got it" on a reminder no longer removes it. The bell now lists the last 30 days, read ones dimmed and marked "read" with their date; the count on the bell is only the new ones, and "Mark all as read" replaces "Dismiss all". |
| 24 | From the email or WhatsApp message: snooze, or turn off, until the event has passed | 🟡 | Works: snooze 1, 3 or 7 days or turn off, from the email, the WhatsApp message or the app. The link only opens from a phone if the phone can reach this Mac (README, Reminders). Reminders go out only while the app is running |
| 25 | A rewards system for students | ✅ | **Stars:** a finished test of 5 or more questions earns 1 star for 85% or more, 2 for 95% or more, 3 for 100% (unanswered count as wrong; a retry-only round earns nothing; test stars stop at 12 a day, which I added and you can change). **Bonuses:** streak 3 days +5, 7 days +10, 14 days +20, 30 days +40; each new badge +5; each report the owner accepts +2. Also 10 badges, 6 owl levels, and treats a parent sets and gives (a child asks, the stars are held, the parent presses Given). Rewards page for the student and for the parent. A child's request for a treat shows in the parent's bell and is emailed to them (if email reminders are on); see row 49 |
| 26 | Upload a syllabus with each exam, so reminders say what is practised, what is left and what went badly | ✅ | Paste text or upload a text file or a text PDF; chapters are matched without AI and the parent confirms; lines that match nothing are shown. Reminders and a "How prepared are they?" view (parent) and "How ready am I?" (student) list each chapter as not started, needs work (under 60% right), still to finish, or done. A photo or scanned syllabus ⬜ (needs OCR) |
| 27 | Content Library: use the computer's camera to take pictures, as well as uploading files | ✅ | A "Use the camera" button on every upload form (owner and parent), taking one picture per page; several pictures become the pages of one paper. Tried in a browser with a stand-in camera (this computer's real camera was not tried). Where a browser can't open the camera, the phone's or computer's own camera app is used instead. Pictures are stored as "needs OCR" until request 31 |
| 28 | Owner picks the grade and subject for what is uploaded | ✅ | Grade and subject pickers on every upload; a parent must choose both |
| 29 | A specific way to upload previous-year papers and worksheets | ✅ | "Previous-year or question paper" and "Worksheet" uploads take the year, exam name, school, total marks and whether answers are included. Several files or pictures are kept together as pages |
| 30 | A parent can ask to add to the Content Library; the owner decides who may | ✅ | A parent asks on their **Content library** page (they can add papers, worksheets, PDF books and notes); the owner approves, declines, or stops access on **Library access** |
| 31 | Read the papers: extract the questions, judge their difficulty, learn how they are worded and marked | 🟡 | Built, **not yet run on a real paper**: Claude reads a PDF, picture or text file (pages are looked at, so scans, tables and Hindi/Sanskrit fonts work without separate OCR), and records every question with its type, options, answer, marks, difficulty and why, thinking level and chapter, plus how the paper is set out and marked. Needs your Claude API key. `eval-extract` measures it against papers you mark by hand: ⬜ until you mark a few |
| 32 | Put the extracted questions into the question bank by difficulty | ✅ | They wait on the **Knowledge base** page (owner area). The owner fixes any wrong field, then approves or rejects each one (or approves all that are ready); an approved question goes into the bank in its chapter, at its difficulty, and can be taken back out. They are kept outside git, in `desktop/var/knowledge` |
| 33 | Make more questions in the same style, difficulty and marking as the uploaded ones, and grow the bank as students use it | ⬜ | Depends on 31 and 32. **Decided 30 December:** a request for a practice test in Study plan (by a parent or student) builds the paper from bank questions and newly generated ones; each generated set is appended to the shared bank for all students. Sets that pass the automatic checks go **live at once**, and the owner reviews them afterwards. Plan: origin tags, Maths variants made in code, the automatic checks, a review queue, then a live pilot (needs the Claude key) |
| 34 | Ask the parent for consent before the feature works: their data may be used to improve the question bank and the app's learning. Save the answer, so the owner can decide who has access | ✅ | The parent must tick two boxes (they may share the papers; OwlMate may use them to improve the question bank and its learning). The app saves the answer, the date, the version and the exact wording, plus a history of every step, so the owner can see it later. Nothing can be shared until the parent agrees and the owner approves. A parent can withdraw at any time; if the wording changes, they are asked again |
| 35 | When a child marks a question incorrect or out of syllabus, it goes to the owner with all the details: grade, school, board, subject, the question's level, the topics and difficulty the child had chosen, any exam syllabus, and the child's words | ✅ | Saved as a snapshot at that moment. If the child marked it from the results page, the same details are included |
| 36 | The owner accepts or rejects the feedback, and the question bank learns from it | ✅ | Accept: the question leaves practice for everyone until the owner corrects it (editing its text puts it back) or puts it back by hand; the same kind of report from other students on that question is closed with it. Reject: nothing changes. Every decision is kept with its reason. Learning is limited to this for now: accepted reports are not yet used to write new questions (needs part 2 of request 31) |
| 37 | The owner is notified when this happens, in the app and by email | ✅ | A bell beside the owner's name, and an email with the same details (at most 5 an hour; the rest wait and are counted in the next email). Needs email set up |
| 38 | The student is notified in the app: that the report was sent, and what the owner decided | ✅ | In the bell beside their name, with the owner's note |
| 39 | When adding to the Content Library, allow several files at a time, and a zip file | ✅ | Choose as many files as you like: each is added as its own item (tick "pages of one paper" to keep them together). A zip is opened safely: every PDF, picture or text file in it becomes its own item, and anything left out (wrong type, password-protected, already added, over the size limit) is listed with the reason. Up to 200 files per zip. Same for the owner and for approved parents |
| 40 | For each uploaded content, a button "Add to knowledge base" that starts the flow | ✅ | On every item of the owner's Content library (not links). It asks for the grade and subject if missing, an optional page range for a PDF, and a tick to confirm the pages are sent to Anthropic's Claude; then shows progress, how many questions were found, and the tokens used. Pictures of one paper taken in parts are read together. A parent's file can only be sent if that parent agreed to AI reading in the current wording (the consent now has a third box, so parents are asked again) |
| 41 | Read the school Maths papers the user scanned (4 PDFs, 6 more files and 5 zips of phone photos) into the Grade 6 Maths question bank | 🟡 | Done by reading every page myself (the same job the "Add to knowledge base" button will do with an API key): **794 questions from 38 papers** (cyclic tests, term exams, worksheets, 2021 to 2026). 107 are multiple choice (playable now); 687 are short-answer or fill-in questions kept with a model answer and marking points, for sample papers and AI grading later. All are drafts waiting for the owner's approval. They are kept outside git in `desktop/var/knowledge` (they come from school papers). Topics the book chapters don't cover (decimals, ratio, algebra, mensuration and others) are in a new chapter 11, "More Grade 6 topics (from school papers)". Skipped: drawing and construction questions and questions that depend on a picture I couldn't read. Every answer was worked out again and checked by a script, not copied from the handwritten marks |
| 42 | Add chapters for all subjects, from the real books | 🟡 | English now follows *Poorvi* (15 lessons in 15 new chapters). Science and Social Science each gained 8 to 15 questions per chapter from the books' text; chapter titles match the books. Written from the books' text; the answer key still needs a person's review. The answer-length pattern was fixed on 27 December by lengthening short wrong options in 262 questions: the right answer is now the longest option in 28% of all multiple-choice questions (it was 38%; chance is about 25%). Hindi (39%) and Social Science (37%) are still a little high |
| 43 | Put the 794 Maths questions from the school papers into the question bank in git, without the scanned papers | ✅ | Merged into `data/grade6/maths` (chapters 1 to 10, and a new chapter 11 for topics the book doesn't cover): Maths now has 874 questions. The scans, PDFs and photos stay out of git |
| 44 | Practice by board, subject, difficulty and kind of question: Objective (multiple choice), Short answer, Long answer, or All | ✅ | The student picks subject, topics, difficulty (Any is the default) and kind (All is the default); each button shows how many questions it would give. A written question worth 3 marks or more is a long answer, whatever its type (107 questions today, from the Maths papers); worth 1 or 2 marks, a short answer. Every question carries a board (CBSE when none is written, ICSE, State, Other) and a student only gets questions of their own board. "Medium" in your request was read as the board |
| 45 | Practise written answers (short answer, fill in the blank, long answer) | ✅ | The student writes an answer, sees the model answer and marking points, then gives themself marks in halves. Half the marks or more counts as right in progress and Retry wrong; parents see the written answer and the marks. The app doesn't mark written answers itself: AI marking is Phase 3 |
| 46 | Every question uploaded by the owner, or by a parent who agreed, is filed in the shared question bank by grade, board, subject, chapter, type and difficulty, and is available to all students | 🟡 | A new question paper or worksheet with a grade and subject is read by Claude by itself a minute after upload (`OWLMATE_AUTO_READ`), for the owner and for a parent who agreed to AI reading. The questions wait on the owner's Knowledge base page and, once approved, every student of that board sees them (not only the uploader's child). The board comes from the owner's choice, or from the parent's children when they all follow one board. **Needs the Claude key and has not been run on a real paper.** Books and notes still need the "Add to knowledge base" button |
| 47 | When a parent withdraws their consent, what they uploaded cannot be removed. Say so in the consent wording | ✅ | The wording now says withdrawing does not undo anything: what was added, and any questions made from it, stay in the library and question bank, and the parent can no longer remove them. The wording version is now `2026-12-27.1`, so every parent is asked to agree again before adding more. After withdrawing, a parent's "Remove" is refused; the owner can still remove items |
| 48 | Written questions worth 3 marks or more are long answers | ✅ | See row 44 |
| 49 | Notify the parent when a child asks for a treat | ✅ | A message in the parent's bell (with an Open Rewards button) and an email, sent when the child asks. The email is skipped if the parent turned email reminders off or mail isn't set up, and a failing mailbox never blocks the child. The notice clears when the parent decides or the child cancels. WhatsApp isn't used for this. Schema v17 |
| 50 | Build the paper (PDF) generator from Phase 2; renamed **Practice Test Generator** and made part of **Study plan** (not its own tab) | ✅ | A second tab on the parent's Study plan page, beside the academic calendar. Choose the child, subject and what it covers, then how it is set out; preview the test; download it as a PDF, or with the answer key and marking scheme. Tests are saved so they can be opened or downloaded again. Needs two new packages (`fpdf2`, `uharfbuzz`; run `pip install -r requirements.txt`) and a system font (Arial Unicode on a Mac; `OWLMATE_PDF_FONT` for another). Schema v18. **Not built:** Word output, owner-made tests |
| 51 | The practice test can use a syllabus (an exam's, or one uploaded there) and copy an old paper's pattern | ✅ | **Covers:** tick chapters, or pick an exam from the child's calendar that has a syllabus attached (its chapters are ticked), or paste or upload a syllabus there (text, or a PDF with real text; matched to chapters without AI). **Set out:** choose the sections yourself (how many objective, short and long questions and the marks each), or upload any old paper: a paper with text is read on this computer for its total marks and question split; a scan or photo is read by Claude only after the parent ticks that the pages may be sent (not kept). The detected sections fill the table and can be changed, and the test warns if it can't reach the old paper's marks. The Claude path is tested with a stand-in and **not yet run on a real scan** |
| 52 | A "Reset Selections" button on the Practice Test Generator and the other pages with selections | ✅ | Puts a page's choices back to how it opened: the Practice Test Generator (child, subject, chapters, syllabus, sections, template, mix and heading), the student's Practice page (subject, topics, level, kind, count and the typed topic list), the Study plan calendar (who is shown, the chosen day) and the Progress subject tabs. Checked in a browser on the generator; the other pages are type-checked only |
| 53 | Sections of the practice test can be added, removed, reordered and customised, with subject sections: unseen passage and writing tasks (letter, story, notice, paragraph, dialogue) for English, Hindi and Sanskrit; Map work for Social Science; Diagrams for Science | ✅ | Each section has its own heading, kind, how many and marks each; objective, short and long sections from the bank can be repeated; **Your own questions** (typed, any subject). Library tasks are original and written for Grade 6: 7 unseen passages (3 English, 2 Hindi, 2 Sanskrit), 30 writing tasks, 8 map tasks and 8 diagram tasks, each with marking points. Map work and diagrams follow the chosen chapters; the PDF leaves ruled lines, an outline-map box or a blank drawing box, and the answer key has the marking points. **The outline map itself is not drawn** (the student uses the one their teacher gives), and the library is small, so a test asking for many tasks will repeat them with a warning |
| 54 | A parent assigns a practice test to one or more children with a date and time to finish by; the child sees it and is alerted | ✅ | **Give this test to a child** on the test preview: choose the children, the finish-by date and time, and a note. The child gets a message in their bell, has the test on their Study plan page ("Practice tests to complete") with the PDF (never the answer key) and an "I've finished it" button, and gets "Due soon" (under a day left) and "Overdue" alerts. The parent is told in the bell and by email if it is overdue, and in the bell when it is done, and sees every test given with To do / Overdue / Done. A parent can take a test back. Warns if a child is in another grade or board. Schema v19. **Not built:** taking the test on the screen (the child prints it or reads the PDF), and the parent marking it |
| 55 | Chapter detection pulled Sanskrit chapters for a Hindi syllabus, and was inaccurate | ✅ | **Causes found and fixed:** (1) Hindi and Sanskrit words were being cut into single letters at every vowel sign, so unrelated chapters matched; words now stay whole, with Devanagari digits, spelling variants and Hindi/Sanskrit filler words handled. (2) "Chapters 1 to 5" with no subject matched chapters 1 to 5 of every subject; chapter numbers now count only for a chosen subject, otherwise the page asks for one. (3) With no subject chosen, only the clearly best subject is used and a Devanagari syllabus can only be Hindi or Sanskrit; if the two fit equally (shared grammar titles) nothing is guessed and the parent is asked. "पाठ" and "अध्याय" count as chapter words. **Measured** on the real question bank (`evals/matching/run.py`): chapter titles, titles with extra words, titles missing a word, sub-topics, and three-title syllabi are found 100% of the time, with no chapter from another subject. Real teachers' wording will differ, so it is still a suggestion the parent confirms |
| 56 | Read the school Science papers the user scanned (27 PDFs, 151 pages of phone photos) into the Grade 6 Science question bank | 🟡 | Done by reading every page myself. **1,036 new questions** (236 multiple choice, 8 true/false, 169 fill in the blank, 532 short answer, 99 long answer) from cyclic tests, term exams, annual and final exams and worksheets, 2020 to 2026, two schools. They are filed by chapter in `data/grade6/science`: chapters 1 to 12 follow the book, and a new **chapter 13, "More Grade 6 topics (from school papers)"** holds 247 questions on topics the school teaches that the book chapters do not cover (light and shadows, reflection, the pinhole camera, electricity, parts of a plant, flowers, waste, biomes, fibres). All were marked reviewed and approved (`curated`) on 29 December after the owner asked; the answer key was worked out again from the questions, not copied from handwritten marks. **Left out:** Class 7 papers that were mixed into the scans (4 tests), two repeated copies of a paper, and questions that depend on a picture, graph or drawing I could not read. No scans or photos are in git, and no student names, marks, handwriting or addresses were copied. **Known limits:** the answer-length bias was reduced on 30 December (46 questions had their wrong options reworded; none is now clearly longer, though 36% are still the longest option by a little, against about 25% by chance), a few answers (for example 'incorrect statement' items) were judged from the question alone, and some drafts repeat an idea from another paper in different words |
| 57 | The student can download a generated practice test | 🟡 | A child downloads the PDF of a test a parent gave them (never with the answer key) from **Practice tests to complete** on the Study plan page (row 54). **Not built:** a child asking for their own generated test (row 33 needs the generator) |
| 58 | An **Answer Key** tab where the student can get the answer key to a test, once they have handed in their handwritten answers | ✅ | On the child's Study plan page, **Practice tests to complete** has two tabs: *My tests* and *Answer Key*. A test appears under Answer Key, with its answer key as a PDF, only after the child has handed in their pages; before that the key is refused (403). Once a parent has marked it, **See my result** shows the score and what went well or needs practice |
| 59 | Handwritten answers are handed in and **marked by the parent by hand** (AI marking comes in a later phase) | ✅ | **Child:** *Hand in my answers* takes several photos (the camera on a phone) or PDFs. **Parent:** on *Given to children* press *Mark this test*: see the child's pages, *Show the answer key*, enter the marks for each question (in halves, up to what it is worth), *Save draft* or *Finish marking*; a parent can also add the pages themselves, or mark with no pages. Marks can be changed later. **Progress:** a marked test is saved as a finished round, so its bank questions count in topic mastery, *Going well* (new) and *Needs more practice*, for the child and the parent. **Marked sheet:** a parent may upload the marked sheet, only after ticking that OwlMate may learn from it; kept in `desktop/var/submissions` (not in git). The child and parent are told in their bell. Schema v20. **Not built:** AI marking and grading from the marked sheets (Phase 3, measured first). Stars and topic mastery for these tests are rows 60 and 61 |
| 60 | Stars for a marked test | ✅ | When a parent finishes marking, the child earns stars by the share of the marks they got: 85% one star, 95% two, 100% three (the same as any test). A test needs at least 5 questions, shares the 12-a-day cap with other tests, and pays **once**: a later re-mark never pays again. Streak bonuses and new badges are checked too, and the child's bell says how many stars they earned. Schema unchanged (uses `reward_events`) |
| 61 | Parent-typed, passage, writing, map and diagram questions count in the test score **and** in topic mastery | ✅ | They always counted in the score. Now each can be filed under a chapter: map work and diagrams use the chapter they were made for, and for any other question the parent picks **Counts towards** a chapter while marking (or leaves **Only the test score**). In the progress report they show as a topic named after their section (for example *Quick questions*), in **Going well** or **Needs more practice**. They are not part of a chapter's "mastered" count, which is only for bank questions. Schema v21 |
| 62 | A child asks for their own generated test | ⬜ | Held until the question generator exists (row 33). You chose to wait |
| 63 | Read the school Sanskrit papers the user scanned (17 PDFs, 110 pages of phone photos) into the Grade 6 Sanskrit question bank | 🟡 | Done by reading every page myself. **1,691 new questions** (998 multiple choice, 533 short answer, 160 long answer) in `data/grade6/sanskrit/ch01` to `ch24` and two new chapters: **25** *School paper questions* (passages, dialogues, stories, "fill the story" and putting events in order, with comprehension questions) and **26** *Subhashitas and shlokas* (including the trees, farmers, kind words, effort and ant shlokas). Topics: varna and uchcharan sthan, splitting and joining letters, translation both ways, noun and verb tables (including लोट् and लङ्), tenses, number, time, vibhakti, synonyms and antonyms, odd one out, avyaya, body parts. 66 repeats were skipped. They were marked reviewed and approved (`curated`) by the owner on 30 December, so students can practise them. Many papers repeat each other (the 2023 and 2024 annual exams each appear twice); pages that were too blurred to read (IMG_4033 page 6, IMG_4054 page 4, IMG_4080 page 5) and drawings were left out. Some short-answer "table" questions are long model answers (a full noun or verb table). **Known limits:** the correct option is the longest in 44% of the multiple-choice questions (counting ties) and clearly longer in 3%; answers were judged from my own knowledge of Sanskrit grammar, so a Sanskrit teacher should spot-check the tables and the passages. No scans are committed |
| 64 | Read the school Hindi papers the user scanned (26 PDFs, 204 pages of phone photos) into the Grade 6 Hindi question bank | ✅ | **720 questions drafted from the papers, approved by the user on 30 December 2026 and live for children.** All 26 PDFs were opened; the passages, grammar and poem pages that could be read were turned into questions. Several PDFs repeat the same exam (IMG_4165, 4231, 4239, 4292) and about a third of the pages are blurred or sideways, so those were only partly read; the lesson-based answers (poems, Bal Ramkatha) are limited to what the scan itself supports. Answer lengths were rebalanced on 30 December: the correct option is now clearly longer (over 30%) than every wrong one in 17% of the new multiple-choice questions, down from 32%; it is still the longest or tied for longest in about 57%, so a parent should still glance at this before approving. Marked `curated`. |
| 65 | Read the school Social Studies papers the user scanned (18 PDFs, 128 pages of phone photos) into the Grade 6 Social Science question bank | ✅ | **509 questions drafted from the papers, approved by the user on 30 December 2026 and live for children (`curated`).** All 18 PDFs were read page by page (cyclic tests, first-term, second-semester and annual exams, and worksheets on Ashoka, landforms and the Earth's motions). IMG_4346 is the same 2022 paper as IMG_4340 (blurred), and a few other pages repeat earlier papers. Questions that need the picture (map marking, station tables, unreadable symbols) were left out, and the handwritten answers on the scans were not used; the answers are written fresh from the NCERT-style textbook content. The papers cover topics outside the 14 chapters (solar system, the Vedic period, Gupta and Mauryan history, stereotypes, Ladakh and Kerala), so they went into a new **chapter 15, School paper questions (Social Science)**, and into chapters 1 to 14 where they fit. Multiple-choice answer positions were mixed across A to D, and the correct option is clearly longer (over 30%) than every wrong one in about 15% of them; most questions are medium difficulty (396 of 509, 99 easy, 14 hard). Please check the Gupta, Mauryan and Vedic answers and the time-zone sums first. |
| 66 | Read the school English papers the user scanned (26 PDFs, 175 pages of phone photos) into the Grade 6 English question bank | ✅ | Done by reading every page myself. **900 new questions** (441 short answer, 358 fill in the blank, 70 long answer, 19 multiple choice, 12 true/false; 609 medium, 213 easy, 78 hard), written the way the papers ask: unseen passages and poems, grammar (tenses, voice, speech, tags, modals, articles, prepositions, conjunctions), vocabulary, writing tasks with model answers (letters, emails, stories, diary, dialogue, article, paragraph) and some literature. They went into the grammar chapters 1 to 7 and four **new chapters: 24 Reading comprehension, 25 Writing skills, 26 More grammar, 27 Literature from the school's English book**. **Approved by the user on 30 December 2026 and live for children (`curated`).** Class 7 papers, Maths pages and picture-only questions were skipped, handwritten answers were not copied, and literature questions I could not answer from the scans were left out. Please check the writing model answers and the literature answers first. |
| 67 | Hindi grammar split into separate, selectable topics, and long unseen passages | 🟡 | **Each grammar topic is now its own chapter**, so a parent or child can tick exactly the topics a test covers (Practice and the Practice Test Generator list chapters as topics): 14 संज्ञा, 15 सर्वनाम, 16 विशेषण, 17 क्रिया और काल, 18 वचन और लिंग, 19 विलोम शब्द, 20 पर्यायवाची शब्द, 21 वर्णमाला/वर्तनी, **24 मुहावरे, 25 अनेक शब्दों के लिए एक शब्द, 26 तत्सम-तद्भव, 27 श्रुतिसम भिन्नार्थक शब्द, 28 अनेकार्थी शब्द, 29 लोकोक्तियाँ और कहावतें, 30 उपसर्ग और प्रत्यय, 31 विराम-चिह्न और वाक्य-शुद्धि, 32 अपठित गद्यांश, 33 अपठित काव्यांश**. 186 grammar questions from the school papers were moved out of chapter 22 into these (ids unchanged, so history is kept); chapter 22 now holds writing tasks. **231 new questions** (approved by the user on 31 December 2026, live for children): अनेकार्थी 32, लोकोक्तियाँ 38, उपसर्ग/प्रत्यय 44, विराम-चिह्न 13, and **12 long unseen passages (about 163 to 201 words, medium to hard, 85 questions) plus 3 poems (18 questions)**, each with the whole passage inside every question so it can be answered on its own. The book (*Malhar*) has no grammar chapter; its grammar is spread through the lessons (anekarthi in lesson 3, muhavare in lesson 4, shabdon ke roop in lessons 7 and 9, sarvanam in lesson 12), so the topic list follows the book plus the school papers. **Found a defect:** the 266 older unseen-passage questions and 12 passage-comprehension questions from the school papers had no passage in them (for example, a question about Mohenjo-daro with no text to read), so they could not be answered; they are now held back in chapter 34 (hidden, tag `passage-missing`) until the passages are added. The 231 new questions were approved on 30 December and are live. **Not done:** choosing single items inside a topic (for example, picking particular idioms) is not built; today the choice is per topic. |
| 68 | Practice tests laid out like the school papers: a **cyclic test (25 marks, 1 hour)** and a **term / semester exam (80 marks, 3 hours)** for every subject | 🟡 | Chosen in Study plan > Practice Test Generator as "Like a school exam". Each layout is an ordered set of sections: Maths, Science and Social Science by the share of marks that objective, very short, short and long answers had in your uploaded papers; English, Hindi and Sanskrit with reading (a passage), grammar, writing and literature sections, where grammar and literature sections pick questions by theme (idioms, antonyms, tenses, shabdroop...). Every layout adds up to exactly 25 or 80 on paper (a test checks it) and you can still change any section. Tried against the real bank: Maths, Science and Hindi/Sanskrit cyclic tests came to 25 and the term exams to 74 to 83; the app warns when a paper's marks differ from the layout's. **Layouts from your own papers:** when a paper is added to the Content Library (by a parent or the owner) there is a box, "Use this paper as a layout for practice tests"; the paper's sections, counts and marks are read (here, on this computer, for a paper with real text; for a scan, when Claude reads it in the Knowledge base) and then show up in the generator as "<name> (your paper)", a cyclic test if it is 40 marks or fewer and a term exam otherwise. Each made paper shows how alike its split of marks is to the layout (0 to 100%, with a warning under 80%), and **"Make a cyclic test / term exam like my school's"** makes a whole paper in one press. **Still to do:** the passages are few (2 or 3 per language, 4 to 5 marks each) so term exams reuse them, so more long passages are needed (the Hindi session is writing them); Social Science map work is not in the layouts yet; the similarity check compares the split of marks by kind of section, not the themes inside a section yet; layouts from scans need the Claude key. |
| 69 | Hindi exam papers without multiple choice, with long passages and descriptive lesson questions | 🟡 | The Hindi cyclic and term layouts now ask grammar and lesson questions as written answers only: no options. Grammar comes from the grammar chapters (14 to 21, 24 to 31), lesson and poem questions from chapters 1 to 13 and 23, each worth 1 mark with a one-sentence answer. The unseen passage is now **about 190 to 215 words, medium to high complexity, worth 8 marks** (six new passages with five written questions each: title, meaning, vocabulary, reasoning, summary); the two old 60-word passages are kept only so earlier tests still open. **283 written questions were made from the existing multiple-choice ones** (225 grammar, 58 lesson) and were approved on 30 December (live). Cyclic test comes to 25 marks and term exam to 80 on the real bank. **Still thin:** only 58 descriptive one-mark lesson questions (about 4 per lesson), so the literature section repeats and needs more questions written from each lesson. **No multiple choice at all** in the Hindi, English, Sanskrit and Social Science layouts (the choice questions inside the English and Sanskrit library passages are asked as written questions too); Maths and Science keep **3 multiple-choice questions in the 25-mark test and 10 in the 80-mark exam**. Because only 1-mark written questions can fill the "very short" sections, a paper can come out a few marks off 25 or 80 (the app says so) until more 1-mark written questions exist. |
| 70 | Practice: written answers are marked by the app against the answer key, not by the child | ✅ | In Practice, a short, fill-in or long answer is marked as soon as the child presses Check: the app compares what was written with the model answer (the words that matter, accepted alternatives such as "a / b", small spelling slips; Hindi, English and Sanskrit) and gives marks in halves. It is exact for short answers and **rough for long ones** (full marks at about 70% of the key words, in proportion below), and the screen says so, with the key words that were missed. A child who thinks the marks are wrong presses **Incorrect** and says why, which goes to the owner as before. A question with nothing to compare with still falls back to self-marking. No AI is used; marking long answers by meaning needs the Claude key and the golden sets (Phase 3). Parents still mark the papers made in the Practice Test Generator by hand. |
| 71 | Feedback form and a privacy and terms page, for a pilot with other families | 🟡 | **Feedback:** a parent (Feedback in the menu) or a child (Feedback in the menu) sends an idea, a problem, a question, a note about the questions or papers, or some praise; the page they were on and their browser are added to help find a problem. The owner reads it under Feedback (new, read, done), sees who sent it (and the child's class, school and board), can write a reply that the sender sees, and the owner overview shows how many are new. Limit of 20 a day each. **Privacy and terms:** a public page (linked at the foot of every screen and at sign-in) in plain language: what is kept, who sees it, cookies, email, WhatsApp and the AI service, the content library, children, how to remove a child or an account, and the rules of use. **Not done:** a parent still can't delete their whole account on their own (they ask the owner); the owner isn't emailed when feedback arrives; the page is a plain-language summary and has not been checked by a lawyer, which matters for children's data. |
| 72 | Simpler screens for children and parents | 🟡 | **Child:** four tabs (Practice, My tests, Progress, Stars) instead of seven; the "Written answers" and "Ask Maa" tabs are hidden until they work, and Feedback is a link at the foot. Practice opens with a big **Practise now** on each subject (a 10-question round from the topics practised least or worst) beside Choose topics; the difficulty, kind of question, number of questions and "I have a list of topics" choices are under **More options**, with a one-line summary of what is chosen. Under each question there are three buttons (Revisit, Favourite, Incorrect) and the other three under More. **Parent:** four tabs (My family, Tests and calendar, Content library, Account); My family has quick buttons for Make a practice test, Add a paper to the library and Stars and treats. **Not done:** these changes have not been tried by children or on a phone; a first-use walkthrough, subject colours and icons, and Hindi or Gujarati labels are still to do. |
| 73 | Parent home at a glance, test generator under Customise, reminders in one place, checked at phone size | ✅ | **Parent home:** each child's card shows days practised this week against last week, and a short list of what needs you or is coming up (overdue tests, tests waiting for your marks, tests due, exams in the next two weeks), with quick buttons (Make a practice test, Add a paper, Stars and treats) and a Make a test button on each child. **Test generator:** the quick cyclic and term buttons stay on top; the layout, sections, mix and heading options are under **Customise the test**, closed by default, with a one-line summary. **Reminders:** the bell is the one place that lists them: exam reminders and updates are one list, new first, with a heading "Reminders and updates"; the home and the calendar only show the schedule. **Phones:** tried in a 375-pixel-wide browser with a test copy (parent and child): nothing wider than the screen on any main screen; fixed the reminders panel running off the left edge (it is now a full-width panel with a Close button), the parent tabs no longer scroll (Tests, Library), and the Tests link opens the test generator. Testing on the phone also found a marking fault: an answer of "72 degrees" scored 0 against the key "72°". The grader now ignores units and signs, accepts the result of a worked answer ("12 × 6 = 72") on its own, and handles answers that are only a small word or a sign; every written answer in the bank now gets full marks when typed back (3,952 checked). **Not done:** real phones and iPads, a child using it, landscape view, and the owner screens at phone size. |
| 74 | Checked on iPad and phone sizes, landscape, and the owner screens | 🟡 | Tried in a browser set to the sizes of an iPad (768 × 1024 portrait, 1024 × 768 landscape), a phone (375 × 812) and a phone on its side (812 × 375), as a child, a parent and the owner, with a test copy of the app: nothing is wider than the screen on any of the 25 or so screens checked. **Fixed:** on a phone on its side the header took half the screen, so only one answer option showed; the header is now slimmer and the four answer options sit in two columns; the keyboard tip ("press A, B, C, D") is hidden on touch screens; on touch screens text boxes are 16 px (so an iPhone does not zoom in when one is tapped), buttons and boxes are at least 40 px tall and tick boxes are bigger; the test card and the calendar no longer touch; the owner menu has shorter names (Review, Reports, Library, Knowledge, Access). **Not done:** this is a browser pretending to be the devices, not the devices: real Safari on an iPhone or iPad can still differ (the on-screen keyboard covering a box, the address bar changing the height, pressing and holding). The child's iPad should be tried in person, with the app open from the Mac's address, before relying on it. |
| 75 | Friendlier reminders, small goals, star help and quick wins, a celebration for stars and badges, Hindi and Sanskrit on paper, and gentler wrong-answer words | ✅ | **Reminders:** a child sees one short line per exam ("Science test in 5 days. A quick round of 10 questions will help") with a **Practise now** button that opens ten questions on that exam's topics; reading it clears the exam's others; the bell no longer opens by itself at login. Parents keep the numbers. **Small goals:** practice and progress cards show a subject picture and "Goal: 9 more right answers to reach 10" instead of topic and question totals. **Stars page:** "How to earn stars" and "Quick wins" (next star, streak bonus, nearest badge and treat) sit at the top. **Celebration:** a badge runs across the screen with sparkles and a magic chime (made in the browser, no sound file; a speaker button turns it off; less-motion devices get the caption only) when a test earns stars, a badge or a streak bonus. **Hindi and Sanskrit:** an "I wrote it on paper" button, then the child marks themself against the model answer. **Tone:** "Good try! The answer is …" in a calm blue box. Tabs and subjects now have pictures. Checked in a browser: Practise now on all six subjects, phone portrait (no sideways scroll), phone landscape. Not checked: the chime itself (no speaker in the test browser) and real iPad Safari. |
| 76 | Hindi grammar word lists from a bought grammar workbook, covered in the bank | 🟡 | The workbook's lists were read (synonyms, look-alike words, opposites, words with many meanings, one word for a phrase, idioms and proverbs) and the bank was checked against them: opposites 9 of 44 covered, synonyms 11 of 25, idioms 9 of 30, proverbs 6 of 25, one-word substitutes 5 of 20, look-alike words 16 of 44, many-meaning words 8 of 15. **270 new questions** in our own wording fill the gaps (one multiple-choice and one written per word, in chapters 19, 20, 24, 25, 27, 28 and 29), approved by the owner after a spot check, so live. Wording was changed, not copied; the book and the reading notes stay out of the repository. Not done: the book's other chapters (word-building, noun, pronoun, adjective, verb, tense, sentence, punctuation, comprehension). |
| 77 | Three new Hindi grammar chapters from the workbook: sandhi, kinds of words, samas | 🟡 | Read chapters 1 to 4 and the compound-word pages. **488 new questions**: chapter 35 sandhi (199), chapter 36 kinds of words (96), chapter 37 samas (193), in our own wording, approved by the owner after a spot check, so live. The book's remaining chapters are not read yet: word-building (prefix and suffix, already in the bank), noun and its changes including case (karak), pronoun, adjective, verb, tense, indeclinable words (avyay), sentence kinds, punctuation, comprehension, listening and the writing formats. |

### The question bank request

| Piece | Status | Notes |
|---|---|---|
| Grade 6 books received (Maths, Science, Social Science, English, Hindi, Sanskrit) | ✅ | Kept outside git; Maths, Science, Social Science and English extract cleanly |
| Hindi and Sanskrit text from the books | ✅ | The extracted text is garbled (old font encoding), so the pages were turned into pictures and read one by one |
| Skill map: skills, difficulty guide, common wrong ideas, target counts | 🟡 | **Maths done: 69 skills, 3,035 target questions**, checked by the app. Other five subjects ⬜ |
| Questions tagged to skills and wrong options tagged with the mistake behind them | 🟡 | Format and checks built and tested; no question uses them yet |
| Maths questions made by program (answers right by construction) | ⬜ | |
| Questions written from book text for the other subjects | 🟡 | Done by hand in this session for Science, Social Science and English from the books' own text (about 500 new questions). Doing it automatically needs a Claude API key you enter yourself |
| Automatic checks (duplicates, independent solver, reading level) | ⬜ | |
| Sampled owner review with an error-rate bar | ⬜ | Replaces approving in bulk |
| English, Hindi and Sanskrit questions re-done from the real lessons | ✅ | Hindi (13 lessons of *Malhar*), Sanskrit (16 lessons of *Deepakam*) and English (15 lessons of *Poorvi*, chapters 9 to 23) are done, about 9 to 16 questions per lesson. The grammar chapters remain as extra practice. All were approved after the owner's spot check on 27 December |
| Richer answer logging (time taken, hints, option chosen) | ⬜ | Needed to tune difficulty from real answers |

## Phase 1: Foundation (question bank and MCQ practice)

A parent registers and confirms their email, adds children, and each child logs in and practises a
chapter's MCQ and true/false questions with instant feedback, sees results, retries wrong answers,
and sees their progress. The parent sees each child's progress. The owner makes backups with one click.

**Done when:** it runs on the Mac and a parent can register, confirm their email and add a child; the
child can log in, finish a chapter round, see results, retry wrong answers, and see the round on
the progress page; and the parent can see it too. *Met.*

| Feature | Status | Where | Notes |
|---|---|---|---|
| Repo structure | ✅ | Both | Split into 6 service repos plus this one, instead of one monorepo |
| Question schema and validator | ✅ | Both | `python -m owlmate_local check` validates every file and the answer keys |
| Question bank in JSON | 🟡 | Local | **7299 questions in 126 chapters in git** (Maths 874, Science 1,276, Social Science 762 of which 509 from school papers, approved, English 1,155 of which 900 from school papers, approved, Hindi 1,224 of which 231 new grammar and unseen-passage questions await approval, Sanskrit 2,008 of which 1,691 from school papers, approved), plus **794 Maths questions** from school papers kept outside git. Science, Social Science, English, Hindi and Sanskrit chapters were checked against the books' text; Maths chapters 1–10 were drafted from memory. **All were marked reviewed and approved (`curated`) on 27 December** after the owner's spot check, including the 794 Maths questions outside git |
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
| More chapters, all subjects | 🟡 | Local | Every subject now has chapters for the Grade 6 book: Maths 10, Science 12, Social Science 14 (plus a 15th for school-paper topics), Hindi 13 and Sanskrit 16 lessons, and English 15 lessons of *Poorvi* (chapters 9 to 23, after the 8 grammar chapters). Science and Social Science got 8 to 15 new questions each from the books' own text. Still to do: more depth per chapter (about 16 to 23 questions now, against a goal of hundreds), and the owner's review |
| Sanskrit papers | 🟡 | Local | The 16 lessons of the book are drafted as questions (chapters 1 to 16), and the earlier eight basics chapters moved to 17 to 24. Real school papers ⬜ |
| `fill_blank` and `match` question types | 🟡 | Local | `fill_blank` is practised as a short answer: the student writes, sees the model answer and marks themself (no automatic marking yet). `match` ⬜ |
| Mastery scores | 🟡 | Local | "Mastered" = latest answer was right. Not yet a 0–100% score per sub-topic |
| Mastery scores in the cloud DB | 🟡 | Cloud | `mastery_scores` table and a `/mastery` route exist |
| Weak-topic list | ✅ | Local | Sub-topics under 60% |
| Charts: score by chapter, score over time, topic mastery heat map, 4-week activity | ✅ | Local | Student and parent views, from the data already stored |
| Paper generator (Word/PDF) | 🟡 | Local | **PDF built** (rows 50 and 51, the Practice Test Generator in Study plan): a parent picks a child, subject, chapters, sections (objective, short, long: how many and marks each) and an easy/medium/hard mix; questions are picked without repeats, spread over chapters and avoiding the child's earlier papers; the PDF has a heading, instructions, ruled answer lines and an optional answer key with marking points. Hindi and Sanskrit print correctly. **Word (.docx) ⬜**, and "matches your school's exact format" is only approximated by the editable heading and instructions |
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
| Written-answer practice with AI grading | 🟡 | Local | Practice with self-marking is built (request 45), and 687 Maths written questions are in it. AI marking against the marking points, and the golden sets to measure it, are ⬜ |
| Golden sets (teacher-marked answers) | ⬜ | Local | Only the planned format is written down (`desktop/evals/golden/README.md`) |
| Eval script and agreement bar | ⬜ | Local | |
| Weakness diagnosis: rule part | ✅ | Local | |
| Weakness diagnosis: AI explanation and reading suggestions | ⬜ | | |
| NCERT scraper | ⬜ | | |
| Textbook chunking and embeddings | ⬜ | | |
| Study plan generator | 🟡 | | The **academic calendar** half of Study plan is built (requests 18–24). The AI day-by-day plan ⬜; the cloud table exists, no code |

## Phase 4: Multimodal ingest and growing question bank

| Feature | Status | Where | Notes |
|---|---|---|---|
| PDF upload | ✅ | Local | In the owner's content library; text is extracted from digital PDFs |
| Camera capture and OCR for scanned pages and photos | 🟡 | Local | The camera works on every upload form (request 27). Reading scanned pages and photos is done by Claude in **Add to knowledge base** (needs an API key; not yet run on a real paper); there is no separate OCR step |
| QR scan | ⬜ | | |
| Topic weightage settings | ⬜ | | |
| AI question generation | 🟡 | Cloud | `/v1/generate` and an admin route exist; no quality filter |
| Owner review of drafted questions | ✅ | Local | The app owner approves or rejects each question, a whole chapter, or everything at once ("mark all as reviewed"); bulk approvals are flagged as not read and can be re-read later. An approval is tied to the exact question text. Parents can't see or approve drafts. No in-app editing yet |
| App owner (admin) role | ✅ | Local | Separate login, created only at the terminal (`create-admin`); locks after 20 idle minutes; refused by every parent and child page, and the other way round |
| Content library | ✅ | Local | The owner uploads books, question papers, worksheets and notes (PDF, PNG, JPG or text, up to 60 MB, type checked from the file itself) and saves links. Kept on this computer, not in git. PDF text is extracted. Turning sources into questions: the **Add to knowledge base** button (requests 31, 32, 40), untried on a real paper |
| Question states (pending, reviewed, live, featured, under review, retired) | 🟡 | Local | `pending_review` then approved or rejected is built; featured, under review and retired are not |

AI-written questions never reach students until a person approves them.

## Phase 5: Feedback loop

| Feature | Status | Where |
|---|---|---|
| "Unclear / wrong answer / helpful" buttons | 🟡 | Marks and "incorrect" reports work and reach the owner (requests 13–15); "helpful" and automatic quality scoring ⬜ |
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
| Notifications | 🟡 | Local | Exam reminders by email and in the app work; WhatsApp is written but untried; a child's treat request reaches the parent's bell and email |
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
| Skill map for Maths, and the checks that tie questions to it | ✅ |
| Topic-list matching (no AI) | ✅ |
| Academic calendar, exam reminders and alerts (inside Study plan) | ✅ |
| Exam syllabus with a chapter-by-chapter preparation view | ✅ |
| Parents adding to the content library: consent, owner approval, camera and paper uploads | ✅ |
| Practice over several topics with difficulty, count and random order | ✅ |
| Rewards: stars, streaks, badges, levels and parent-set treats | ✅ |
| Paper generator: practice papers as PDF with an answer key | ✅ |
| Emoji marks and mistake reports, with the owner's reports page | ✅ |
| Progress and mastery by subject | ✅ |
| AWS deploy and teardown scripts, with skills | 🟡 (never run on real AWS) |

## Open points

- **Biggest gap now:** depth. Every subject has chapters and all are approved after a spot check, but each chapter has about 16 to 23 questions, not hundreds. The Maths questions
  from school papers (794) are outside git and mostly written-answer, so only 107 are playable.
- **Next up:** more questions per chapter (7) and the rest of the answer-length pattern (42; the worst cases are fixed), then Word output for papers and the written-answer grader (Phases 2 and 3). The calendar and reminders (18–24) are built; WhatsApp still needs trying on a real Twilio account.
- **Content found wrong while testing:** a drafted Maths question uses "HCF" (highest common factor), which the Grade 6 book never uses; it says "common factors". Questions drafted from memory need checking against the books, and the new student reports are the way for you and Aarav to catch more.
- **Reminders were built with defaults you can change:** email first (WhatsApp built, off until set up),
  reminders only while the app runs, and snooze links that use `OWLMATE_PUBLIC_URL` (this Mac only, unless
  you set it up for your Wi-Fi). Say if you want a different choice.
- **Rewards** were built with test-score stars, streak and badge bonuses, stars for accepted reports, levels and parent-set treats (row 25). The daily cap of 12 test stars and the 5-question minimum for a test are my additions to stop test-spamming; say if you want them changed. A parent is told in their bell and by email when a child asks for a treat.
