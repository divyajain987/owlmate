# Contributing to OwlMate 🦉

Thank you for helping make exam preparation better for Indian students! There are two ways to contribute:

1. **Add questions** to the question bank (no coding needed)
2. **Improve the app** (code contributions)

---

## How to add questions (no coding needed)

Questions live in `data/grade6/{subject}/ch{nn}.json`. Every question follows the schema in `data/schemas/question.schema.json`.

### Step-by-step

1. **Fork** this repository (click Fork at the top right of GitHub)
2. **Find** the right file, e.g. `data/grade6/social-science/ch08.json`
3. **Copy** an existing question object as your template
4. **Fill in** your question — see the field guide below
5. **Validate** your JSON at [jsonschemavalidator.net](https://www.jsonschemavalidator.net/) using the schema file
6. **Open a Pull Request** — the CI bot will check your JSON automatically

### Question ID format

```
g{grade}-{subject_code}-ch{nn}-{type_code}-{seq}

Examples:
  g6-ss-ch08-mcq-006       Grade 6, Social Science, Ch 8, MCQ, question 6
  g6-sci-ch03-short-002    Grade 6, Science, Ch 3, Short answer, question 2
  g7-maths-ch05-long-001   Grade 7, Maths, Ch 5, Long answer, question 1
```

Subject codes: `ss` (Social Science), `sci` (Science), `maths`, `eng` (English), `hin` (Hindi)

### Field guide

| Field | Required | What to write |
|-------|----------|---------------|
| `id` | ✅ | Unique ID following the format above |
| `grade` | ✅ | Integer: 6, 7, 8 … |
| `subject` | ✅ | One of: `social-science`, `science`, `maths`, `english`, `hindi` |
| `chapter_no` | ✅ | Integer chapter number |
| `chapter_title` | ✅ | Exact title from the NCERT textbook |
| `sub_topic` | ✅ | Section heading within the chapter |
| `type` | ✅ | `mcq`, `short`, `long`, `true_false`, `fill_blank`, `source_based`, `diagram` |
| `difficulty` | ✅ | `easy` (recall), `medium` (application), `hard` (analysis/evaluation) |
| `bloom_level` | ✅ | `remember`, `understand`, `apply`, `analyse`, `evaluate`, `create` |
| `stem` | ✅ | The question text |
| `options` | MCQ only | Array of `{key, text}` with keys A, B, C, D |
| `correct_answer` | ✅ | For MCQ: option key (e.g. `"A"`). For short/long: model answer text. |
| `marking_rubric` | Short/Long | Array of `{point, marks}` — what the student must include |
| `explanation` | ✅ | Why this answer is correct — shown after the student answers |
| `marks` | ✅ | Maximum marks (0.5–10) |
| `ncert_ref` | ✅ | Page reference, e.g. `"p.126"` or `"pp.130-131"` |
| `tags` | Optional | Useful keywords for filtering |
| `created_at` | ✅ | Today's date: `YYYY-MM-DD` |
| `contributor` | Optional | Your GitHub username |

### Quality checklist

Before submitting, make sure:
- ✅ The answer is correct — verify against your NCERT textbook
- ✅ The explanation is student-friendly (a 11-year-old should understand it)
- ✅ The `ncert_ref` page number is accurate
- ✅ The question ID is unique (check existing questions in the file)
- ✅ Your JSON is valid (no missing commas, unclosed brackets)

---

## Code contributions

We welcome bug fixes, improvements, and new features. Please:

1. Open an **Issue** first to discuss what you'd like to change
2. Fork the repo and create a branch: `git checkout -b feature/your-feature`
3. Follow the existing code style (TypeScript + ESLint)
4. Write tests for new functionality
5. Open a Pull Request with a clear description

### Local development setup

See [README.md](README.md) for the full setup guide.

---

## Code of Conduct

Be kind. This project is built for children's education. Respect everyone's contributions, especially from non-technical contributors who are adding questions.

---

## Questions?

Open an [Issue](https://github.com/divyajain987/owlmate/issues) or start a [Discussion](https://github.com/divyajain987/owlmate/discussions).
