# Drafted questions: what they are and what to check

On 24 December 2026, 472 multiple-choice and true/false questions were drafted by AI (Claude) for
Grade 6. They are marked `"source": "pending_review"`, so **students cannot see any of them until the
app owner approves them** in the app (owner login, then *Review questions*). Chapter 8 of Social
Science (13 questions) is separate: it was written by hand and is already live.

| Subject | Chapters | Questions | Based on |
|---|---|---|---|
| Maths | 1 to 10 | 80 | *Ganita Prakash* (NCERT Grade 6) |
| Science | 1 to 12 | 96 | *Curiosity* (NCERT Grade 6) |
| Social Science | 1 to 7, 9 to 14 | 104 | *Exploring Society: India and Beyond* (NCERT) |
| English | 1 to 8 | 64 | Grammar and vocabulary topics, not book chapters |
| Hindi | 1 to 13 | 209 | The 13 lessons of *Malhar* (NCERT Grade 6 Hindi), read from the book's pages |
| Hindi | 14 to 21 | 64 | The earlier grammar and vocabulary drafts, renumbered |
| Sanskrit | 1 to 16 | 253 | The 16 lessons of *Deepakam* (NCERT Grade 6 Sanskrit), read from the book's pages |
| Sanskrit | 17 to 24 | 64 | The earlier basics drafts (alphabet, numbers, pronouns, verbs, cases, words), renumbered |

**Hindi and Sanskrit were redone from the real lessons on 26 December 2026.** Every question in those
chapters, including the renumbered grammar ones, has new ids, so the earlier bulk approval no longer
applies: they all show as *awaiting review* until the owner approves them again.

## Please check these first

1. **Chapter numbers and titles were written from memory.** The drafts could not be compared with
   the books. Compare each chapter's title with your son's textbook contents page. If a title or
   number is off, edit `chapter_no` / `chapter_title` in that file (and rename the file to match).
2. **English is not tied to textbook chapters.** Its stories and poems were not known, so those are
   grammar and vocabulary topics. Hindi and Sanskrit follow the books' lessons, but I read the lesson
   pages, not the exercises' answer keys, so check the questions against the lesson. In many
   multiple-choice questions the right answer is a little longer than the others; the worst cases
   were evened out, but a sharp student may still notice.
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
