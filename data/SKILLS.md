# Skill maps

Each subject can have a `data/grade<N>/<subject>/skills.json` that lists, chapter by chapter, the skills the
textbook teaches. It is checked against `data/schemas/skills.schema.json` every time the app loads the bank
(`python -m owlmate_local check` shows the result and how many target questions exist so far).

Each skill carries:

- the textbook **section** it comes from, and a one-line **summary**;
- a **difficulty guide**: what easy, medium and hard mean for that skill;
- the **question types** that suit it and its **prerequisite** skills;
- a list of common **misconceptions** (wrong ideas). A wrong option in a question can carry one of these ids, so a
  wrong answer says what the student probably thinks;
- a **target** number of questions. `difficulty_mix` splits it (40% easy, 40% medium, 20% hard).

A question points at its skill with `skill_id`, and `batch` says which generation batch made it, so a sample of
each batch can be reviewed and a bad batch withdrawn together. A question made by a program also names its
`generator`. The loader skips a question whose `skill_id` or misconception id doesn't exist, and says why.

## Status

| Subject | Skill map | Notes |
|---|---|---|
| Maths | 69 skills in 10 chapters, 3,035 target questions | Written from the book's sections. Needs a check by the app owner. |
| Others | not started | |

The Maths map is a **draft**. Chapter titles and start pages come from the book's contents page. The sections
and key facts were checked against the text. The misconception lists are my own judgement of common mistakes.
The textbook PDFs are copyrighted and are not stored in this repository.
