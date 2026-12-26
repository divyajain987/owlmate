# Golden sets (Phase 3)

Nothing here yet. AI grading doesn't ship until it's measured against these files
(see [docs/blueprint/phases.md](../../../docs/blueprint/phases.md)).

Planned format: one JSON file per chapter, `g6-<subject>-chNN.json`, each a list of:

```json
{
  "question_id": "g6-ss-ch08-short-001",
  "answer": "What the student actually wrote.",
  "teacher_marks": [1, 0.5],
  "teacher_total": 1.5,
  "notes": "Optional: why the teacher marked it this way."
}
```

`teacher_marks` has one entry per point in the question's `marking_rubric`, in order.
An eval script will grade each answer with every grader (Claude API, Ollama), then report
agreement with the teacher's marks per grader and prompt version.

Use real answers with names removed. Don't put anything here that identifies the student.


---

# Papers marked by hand (reading papers into questions)

"Add to knowledge base" reads a paper with the Claude API. To know how well it does, mark a few papers by
hand once, and run `python -m owlmate_local eval-extract` after any change (a new model, a new prompt version).
It prints recall (how many of your questions it found), precision, and how often its answer, difficulty,
marks and chapter agree with yours, and saves the result in `desktop/evals/results/` so runs can be compared.

Put each paper in `desktop/evals/golden/papers/` with a file named `NAME.expected.json` beside it:

```json
{
  "file": "maths-half-yearly-2025.pdf",
  "grade": 6,
  "subject": "maths",
  "questions": [
    {"stem": "The question as printed", "type": "mcq", "answer": "B", "difficulty": "easy", "marks": 1, "chapter_no": 3}
  ]
}
```

`type` is one of mcq, true_false, short, long, fill_blank, match, diagram, source_based. `answer` is only compared
for mcq and true_false (A or B for true/false: A is True). Leave out a field you don't want to measure. Use papers
with names and marks removed. The papers themselves (PDF, PNG, JPG) are ignored by git, because they are other
people's; the `.expected.json` files may be committed.
