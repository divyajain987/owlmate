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
