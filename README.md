# 🦉 OwlMate

> Your child's wise study companion: CBSE Grade 6 exam preparation with AI-powered practice, weakness detection, and a parent dashboard.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Data License: CC BY-SA 4.0](https://img.shields.io/badge/Data-CC%20BY--SA%204.0-blue.svg)](LICENSE-DATA)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

## What is OwlMate?

OwlMate helps students prepare for exams **chapter by chapter** and practice **cumulative** tests, the way a
home tutor would. Parents get a live dashboard showing where their child is struggling and what to do about it.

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

## Run it on this Mac (current)

OwlMate is **local-first** for now: one Python process, SQLite and the JSON question bank, all on one Mac.
Run `desktop/start.sh` (see [desktop/README.md](desktop/README.md)), and [docs/blueprint/phases.md](docs/blueprint/phases.md)
for the plan. The cloud services and AWS deploys below are parked until more than one login is needed.

## Repositories

OwlMate is a set of independently deployable services. **This repo** holds the architecture docs,
service key tooling, and local full-stack setup.

| Repo | What it is |
|---|---|
| [owlmate-web](https://github.com/divyajain987/owlmate-web) | Next.js web app |
| [owlmate-gateway](https://github.com/divyajain987/owlmate-gateway) | Public API: sign-in checks, rate limits, orchestration |
| [owlmate-data](https://github.com/divyajain987/owlmate-data) | Data layer: the only service with database access |
| [owlmate-ai](https://github.com/divyajain987/owlmate-ai) | AI answer evaluation and question drafting (Claude) |
| [owlmate-db](https://github.com/divyajain987/owlmate-db) | Versioned database migrations |
| [owlmate-qbank](https://github.com/divyajain987/owlmate-qbank) | Question bank (CC BY-SA) and its sync job: **contribute questions here** |

How they fit together, how they authenticate to each other, and how each one scales:
**[docs/architecture.md](docs/architecture.md)**.

Deploying to your own AWS account, each with one command up and one down:

- **Test server** (one small EC2 server, Docker Compose, about US$20–25/month):
  **[docs/deploy-test-server.md](docs/deploy-test-server.md)**. In Claude Code: the `owlmate-test-server` skill.
- **Production cluster** (ECS Fargate, RDS, load balancer, autoscaling):
  **[docs/deploy-aws.md](docs/deploy-aws.md)**. In Claude Code: the `owlmate-aws` skill.

---

## Run the whole stack locally

Prerequisites: Docker, Node 22+, and a [Supabase](https://supabase.com) project (free tier) for sign-in.

```bash
git clone git@github.com:divyajain987/owlmate.git && cd owlmate
./scripts/clone-all.sh                  # clones the service repos next to this one
node scripts/gen-service-keys.mjs       # one keypair per service → .secrets/ (git-ignored)
cp .env.example .env                    # Supabase URL/keys and ANTHROPIC_API_KEY
docker compose up --build
```

- Web app: http://localhost:3000
- API: http://localhost:8080
- Postgres, `data` and `ai` are deliberately **not** reachable from your machine, as in production.

Check that everything works end to end (dev setups that use `SUPABASE_JWT_SECRET`):

```bash
GATEWAY_URL=http://localhost:8080 SUPABASE_JWT_SECRET=... node scripts/smoke-test.mjs
```

To work on one service, run just that service from its own repo (each README explains how) and point it at the others.

---

## Contributing

- **Questions:** the question bank lives in [owlmate-qbank](https://github.com/divyajain987/owlmate-qbank).
  You don't need to code. See its [CONTRIBUTING.md](https://github.com/divyajain987/owlmate-qbank/blob/main/CONTRIBUTING.md).
- **Code:** open an issue in the relevant service repo, then a PR there. See [CONTRIBUTING.md](CONTRIBUTING.md).

---

## License

- **Code:** MIT License. See [LICENSE](LICENSE)
- **Question bank data:** Creative Commons BY-SA 4.0. See [LICENSE-DATA](LICENSE-DATA)

## Acknowledgements

Question content is derived from NCERT textbooks published by the National Council of Educational Research and
Training (NCERT), India, available at [ncert.nic.in](https://ncert.nic.in).

Built with ❤️ for every parent helping their child study at the dining table.
