# 🦉 OwlMate

> Your child's wise study companion — CBSE Grade 6 exam preparation with AI-powered practice, weakness detection, and a parent dashboard.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Data License: CC BY-SA 4.0](https://img.shields.io/badge/Data-CC%20BY--SA%204.0-blue.svg)](LICENSE-DATA)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

## What is OwlMate?

OwlMate helps students prepare for exams **chapter by chapter** and practice **cumulative** tests — the way a home tutor would. Parents get a live dashboard showing exactly where their child is struggling and what to do about it.

**Key features:**
- 📝 Chapter-wise MCQ + subjective question practice
- 📄 Custom exam paper generator (matches your school's exact format)
- 🤖 AI-powered answer evaluation with partial marking
- 💬 Conversational oral-exam bot ("Maa is testing me" mode)
- 📸 Handwritten answer sheet upload + instant evaluation
- 📊 Weak-topic detection + personalised study plan
- 👩‍👧 Parent dashboard with mastery heatmap
- 📚 NCERT syllabus auto-sync + PDF/camera/QR content upload
- 🔄 Self-improving question bank with feedback loop

**Starting with:** CBSE Grade 6 · Social Science, Science, Maths, English  
**Extending to:** All CBSE grades (same schema, zero code changes)

---

## Quick Start

### Prerequisites
- Node.js 20+
- Python 3.11+
- Docker + Docker Compose (for local full-stack)
- A [Supabase](https://supabase.com) project (free tier)
- An API key from [Anthropic](https://console.anthropic.com) or [OpenAI](https://platform.openai.com)

### 1. Clone & install

```bash
git clone https://github.com/divyajain987/owlmate.git
cd owlmate
npm install          # installs all workspace packages
pip install -r apps/ai-service/requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env.local
# Fill in your Supabase URL, anon key, and LLM API key
```

### 3. Run locally

```bash
# Option A: Everything with Docker Compose
docker compose up

# Option B: Individual services
npm run dev:web      # Next.js on http://localhost:3000
npm run dev:api      # API server on http://localhost:3001
npm run dev:ai       # AI service on http://localhost:3002
```

### 4. Seed the database

```bash
npm run db:push      # Apply schema to Supabase
npm run db:seed      # Import Grade 6 SS question bank
```

---

## Project Structure

```
owlmate/
├── apps/
│   ├── web/                    # Next.js 14 frontend
│   │   └── src/
│   │       ├── app/            # App Router pages
│   │       ├── components/     # UI, student, parent, admin, bot components
│   │       ├── lib/            # Supabase client, utils
│   │       └── hooks/          # Custom React hooks
│   │
│   ├── api/                    # Node.js / Express API
│   │   └── src/
│   │       ├── routes/         # auth, questions, attempts, papers, progress
│   │       ├── services/       # business logic
│   │       └── middleware/     # auth, rate-limit, error handling
│   │
│   └── ai-service/             # Python FastAPI — LLM calls
│       ├── routes/             # /evaluate, /diagnose, /generate, /ocr
│       ├── services/           # LLM clients, RAG, OCR, bot engine
│       └── prompts/            # Versioned prompt templates
│
├── packages/
│   ├── qbank/                  # Question bank utilities (validate, import, export)
│   └── shared/                 # Shared TypeScript types used by web + api
│
├── data/
│   ├── schemas/
│   │   └── question.schema.json   # JSON Schema for all question files
│   └── grade6/
│       ├── social-science/     # ch01.json … ch12.json
│       ├── science/
│       ├── maths/
│       └── english/
│
├── scripts/
│   ├── ncert-scraper.py        # Pull NCERT PDFs for all Grade 6 subjects
│   ├── seed-db.ts              # Import data/ into Supabase
│   └── embed-chapters.py       # Chunk + embed textbook for RAG
│
├── .github/
│   ├── workflows/
│   │   ├── ci.yml              # Lint + test on every PR
│   │   ├── validate-qbank.yml  # Validate data/**/*.json against schema
│   │   ├── deploy-web.yml      # Deploy to Vercel on push to main
│   │   └── deploy-api.yml      # Deploy API Docker image to Railway
│   └── ISSUE_TEMPLATE/
│       ├── add-questions.md
│       ├── wrong-answer.md
│       └── request-subject.md
│
├── docs/                       # Architecture, contributing guides
├── docker-compose.yml
├── package.json                # Workspace root
├── .env.example
├── CONTRIBUTING.md
├── LICENSE                     # MIT (code)
└── LICENSE-DATA                # CC BY-SA 4.0 (question bank)
```

---

## Contributing Questions

The question bank lives in `data/grade6/` as JSON files. **You don't need to know how to code** to contribute questions.

1. Fork this repo
2. Copy `data/schemas/question.schema.json` to understand the format
3. Add your questions to the right chapter file (e.g. `data/grade6/social-science/ch08.json`)
4. Open a Pull Request — the CI bot will validate your JSON automatically

See [CONTRIBUTING.md](CONTRIBUTING.md) for the full guide.

---

## Deployment

| Service | Platform | Free tier |
|---------|----------|-----------|
| Frontend (Next.js) | Vercel | ✅ Hobby |
| API (Node.js) | Railway | ✅ $5 credit |
| AI Service (Python) | Railway | ✅ $5 credit |
| Database | Supabase | ✅ 500 MB |
| File Storage | Supabase Storage | ✅ 1 GB |

---

## License

- **Code:** MIT License — see [LICENSE](LICENSE)
- **Question bank data:** Creative Commons BY-SA 4.0 — see [LICENSE-DATA](LICENSE-DATA)

---

## Acknowledgements

Question content is derived from NCERT textbooks published by the National Council of Educational Research and Training (NCERT), India, available at [ncert.nic.in](https://ncert.nic.in).

Built with ❤️ for every parent helping their child study at the dining table.
