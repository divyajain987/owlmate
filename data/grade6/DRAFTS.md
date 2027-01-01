# Drafted questions: what they are and what to check

On 24 December 2026, 472 multiple-choice and true/false questions were drafted by AI (Claude) for
Grade 6. They were first marked `"source": "pending_review"`, which hides a question from students until the app
owner approves it. **On 27 December 2026, after the owner's spot check, every question was changed to
`"source": "curated"`, so students can now see all of them.** Chapter 8 of Social
Science (13 questions) is separate: it was written by hand and is already live.

| Subject | Chapters | Questions | Based on |
|---|---|---|---|
| Maths | 1 to 10 | 80 | *Ganita Prakash* (NCERT Grade 6) |
| Science | 1 to 12 | 240 | *Curiosity* (NCERT Grade 6) |
| Social Science | 1 to 14 | 253 | *Exploring Society: India and Beyond* (NCERT) |
| English | 1 to 8 | 64 | Grammar and vocabulary topics, kept as extra practice |
| English | 9 to 23 | 191 | The 15 lessons of *Poorvi* (NCERT Grade 6 English), written from the lesson text |
| Hindi | 1 to 13 | 209 | The 13 lessons of *Malhar* (NCERT Grade 6 Hindi), read from the book's pages |
| Hindi | 14 to 21 | 64 | The earlier grammar and vocabulary drafts, renumbered |
| Sanskrit | 1 to 16 | 253 | The 16 lessons of *Deepakam* (NCERT Grade 6 Sanskrit), read from the book's pages |
| Sanskrit | 17 to 24 | 64 | The earlier basics drafts (alphabet, numbers, pronouns, verbs, cases, words), renumbered |

**Hindi and Sanskrit were redone from the real lessons on 26 December 2026.** Every question in those
chapters, including the renumbered grammar ones, has new ids, so the earlier bulk approval no longer
applies: they all show as *awaiting review* until the owner approves them again.

## Please check these first

1. **Chapter titles for Science, Social Science and English now match the books.** The first 8 questions of
   each Science and Social Science chapter were drafted from memory on 24 December. On 27 December about
   500 more were written from the books' own text. Maths chapters 1 to 10 are still from memory.
2. **English chapters 9 to 23 follow the 15 lessons of *Poorvi*;** chapters 1 to 8 stay as grammar practice.
   Read each question against the lesson and the answer key. In many multiple-choice questions the right
   answer is a little longer than the others (about 57% in the new Science, Social Science and English
   questions), so a sharp student may notice a pattern.
3. **Maths, chapter 4 (Data Handling):** the questions on mean, range and mode may be ahead of what
   the chapter covers. Reject any that his class has not reached.
4. **No page references** (`ncert_ref`) were added, because the real page numbers weren't available.
5. **Read every answer and explanation.** Each question has one correct option; the arithmetic in
   the Maths questions was checked by a script, and the rest was checked by reading.

## How the drafts were checked by script

- Every file passes the schema (`python -m owlmate_local check`).
- No duplicate ids or duplicate questions.
- Correct answers are spread across A to D (98, 87, 81 and 88), and true/false is 59 true, 59 false.
- The correct option is the longest one in 20% of multiple-choice questions, which is about chance.

## Reviewing in bulk

If you decide to approve questions without reading them all, the app records those approvals as
**bulk** and keeps them visible as "Approved in bulk, not read", so they can be found and checked later.
A question that was never read has not been checked against the textbook: the list above still applies.

## After you review

Approved questions go live straight away. When you are happy with a whole chapter, you can change
`"source": "pending_review"` to `"source": "curated"` in its file to make them permanent in git
(keeping them in the app either way). Ask for help if you want that done in bulk.

## Science questions read from school papers (29 December 2026)

1,036 Science questions were written from scanned school papers (27 PDFs). They were marked reviewed and approved (`curated`) on 29 December in `data/grade6/science/ch01.json` to `ch12.json`, plus the new chapter 13. The scans themselves are not in git. Please spot-check the answers, especially the multiple-choice 'incorrect statement' items and the arithmetic ones.

## Sanskrit questions read from school papers (30 December 2026)

1,691 Sanskrit questions were written from scanned school papers (17 PDFs, 110 pages) in `data/grade6/sanskrit/ch01.json` to `ch26.json`: 998 multiple choice, 533 short answer and 160 long answer. Chapters 25 (*School paper questions*) and 26 (*Subhashitas and shlokas*) are new. They were marked reviewed and approved (`curated`) on 30 December after the owner asked.

Please check these first: the noun and verb **tables** (every vibhakti and lakara form), the Hindi translations of the passages, stories and shlokas, and the questions about **लोट्, लृट् and the verb पा/पिब्** (for example पास्यति). The correct option is the longest in 44% of the multiple-choice questions (counting ties) and clearly longer in about 3%.

## Hindi questions read from school papers (30 December 2026)

720 Hindi questions were written from the scanned school papers (26 PDFs). They are in `data/grade6/hindi/` (chapters 22 and 23 are new; the rest go into chapters 1 to 21) and are marked `pending_review`, so children do not see them until they are approved.

Please check these first: the answers to lesson-based questions (the lesson texts were not in the scans, so only answers the page supports were written), the model answers for essays, letters and stories, and the multiple-choice answer lengths (rebalanced once: the correct option is clearly longer than every wrong one in 17% of them, down from 32%, and is still the longest or tied for longest in about 57%). Some PDFs were blurred or sideways and only partly readable.

The Hindi school-paper questions were approved by the user on 30 December 2026 (`source: curated`).

## Social Science questions read from school papers (30 December 2026)

509 Social Science questions were written from the scanned school papers (18 PDFs). They are in `data/grade6/social-science/` (chapter 15 is new; the rest go into chapters 1 to 14) and were approved by the owner on 30 December 2026 (`source: curated`).

Please check these first: the Gupta, Mauryan and Vedic answers (written from general textbook knowledge, not from the scans), the time-zone sums (4 minutes per degree of longitude), the Himalayan range names, and the multiple-choice answer lengths (the correct option is clearly longer than every wrong one in about 15% of them, and most questions are medium difficulty). Questions that depended on a picture (map marking, symbols, station tables) were left out, and handwritten answers on the scans were not copied.

## English questions read from school papers (30 December 2026)

900 English questions were written from the scanned school papers (26 PDFs, 175 pages). They are in `data/grade6/english/` (chapters 24 to 27 are new; the rest go into the grammar chapters 1 to 7) and were approved by the owner on 30 December 2026 (`source: curated`).

The papers ask mostly short answers, fill-in-the-blank, grammar rewrites and writing tasks, so only 19 of the 900 are multiple choice. Please check these first: the model answers for letters, emails, stories, diary entries, dialogues and articles (written fresh, not copied), the answers to the literature questions (only answers I was sure of are included), and the passages, which are short summaries in my own words of the passages printed in the papers. Class 7 papers, Maths pages and questions that depended on a picture were left out, and handwritten answers on the scans were not copied.

## Answer-length fix (30 December 2026)

In 52 multiple-choice questions across all six subjects the correct option was clearly the longest (30% or more longer than every wrong option, and at least 20 characters long). The wrong options were lengthened (the correct option and its letter did not change). The pattern now shows in about 10% of multiple-choice questions if one-word options are counted, and in 3.3% if they are not (it was 12% and 5%). About 100 questions in Hindi, English and Social Science are still 1.3 to 1.5 times longer than the next option; that is within natural variation.

## Hindi grammar: three new chapters from the same workbook (1 January 2027)

Chapters 1 to 4 and the compound-word pages of the workbook were read, and three topics the bank did not have at all were added as new chapters, again from facts only with every question, option and explanation newly written: chapter 35 **sandhi** (the five kinds of vowel sandhi; 199 questions), chapter 36 **kinds of words** (by origin: words from other languages, local words and mixed words; by build: root, joined and special-meaning words; by meaning; changing and unchanging words; 96 questions) and chapter 37 **samas** (the six kinds of compound words; 193 questions). 488 questions in all, each word with a multiple-choice, a split or join question and a written question, plus definition and true-or-false questions. They were approved by the owner after a spot check, so they are `curated` and live. Wrong options match the right one in length, and the right answer is spread evenly over A to D. Two compound words the book labels one way but many teachers label another (पीतांबर, पुरुषोत्तम) were left out on purpose. Batch tag: `hindi-grammar-book-2027-01-01-b`.

## Hindi grammar: words and idioms from a grammar workbook (1 January 2027)

The owner read a Class 6 Hindi grammar workbook they bought for their own use and asked for its word lists to be covered in the bank. Only the facts were used (which word is the opposite of which, what an idiom means, which words sound alike). Every question, option, explanation and example sentence was written fresh and none of the book's wording or example sentences were copied. The book itself and the page notes stay outside the repository.

270 questions were added as `pending_review` and then approved by the owner after a spot check (so they are `curated` and live) for the words the bank did not yet test: 35 opposites (chapter 19), 14 synonym sets (20), 21 idioms (24), 15 one-word substitutes (25), 16 pairs of look-alike words (27), 7 words with several meanings (28) and 19 proverbs (29). Each word has one multiple-choice question for practice and one written question (the written kinds are what the Hindi exam layouts use). Wrong options come from the same list and are picked to be about as long as the right one; the right answer is spread evenly over A to D, and words with a second fair opposite are kept out of the wrong options. Batch tag: `hindi-grammar-book-2027-01-01`.

## Hindi grammar topics and unseen passages (31 December 2026)

The Hindi bank was reorganised so every grammar topic is its own chapter (14 to 21 and 24 to 31), with the unseen passages in chapters 32 (prose) and 33 (poems). Questions moved out of chapter 22 keep their ids. 231 new questions were written (approved by the owner on 30 December 2026, `source: curated`): anekarthi shabd (28), lokoktiyan (29), upsarg and pratyay (30), viram-chihn and vakya-shuddhi (31), 12 prose passages of about 163 to 201 words and 3 poems with 7 questions each (32, 33). Each passage question carries the whole passage in its text.

**Held back:** 278 older questions (266 'apthit gadyansh' and 12 'gadyansh-bodh') in chapter 34. They were written from the scanned papers but the passage itself was never saved with them, so they cannot be answered. They are `pending_review` and tagged `passage-missing`. To bring them back, the passages need to be read again from the papers and added to each question.

Please check first: the meanings of the lokoktiyan and anekarthi words, the prefix and suffix splits (for example समाज + इक), and the facts in the passages (Nalanda, Chipko, Dhyan Chand, ISRO dates). Multiple-choice answer lengths were balanced; in about 15% of the new multiple-choice questions the correct option is still 1.3 to 1.4 times the longest wrong one.

## Hindi written-form questions and long passages (30 December 2026)

283 Hindi questions without choices were made from existing curated multiple-choice questions (225 grammar in chapters 14 to 31, 58 lesson questions in chapters 1 to 13 and 23). They keep the right answer of the original and are approved by the owner on 30 December 2026 (`source: curated`), with the tags `written-form` and `from:<original id>`. Lesson questions ask for a one-sentence answer worth 1 mark. Six new unseen passages of about 190 to 215 words (8 marks each, written questions only) are in `desktop/owlmate_local/paper_library_hindi.py`; please check the facts and the model answers.

