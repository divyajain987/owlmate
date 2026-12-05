---
name: owlmate-aws
description: Deploy the OwlMate PRODUCTION cluster (web, gateway, data, ai, RDS Postgres, migrations, question bank on AWS ECS Fargate, deploy/aws), check its status, update it, scale it, or tear it down. Use when the user asks about the production / full / ECS cluster deployment. Not for the single-server test setup (that is the owlmate-test-server skill). Teardown only on the user's explicit request.
---

# OwlMate on AWS (production cluster)

This is the production setup. The temporary single-server test setup is separate (`deploy/ec2`,
`docs/deploy-test-server.md`, the `owlmate-test-server` skill); don't mix their files or docs.

Everything runs from `deploy/aws/` in this repo. The scripts do the work; your job is to run them in the
right order, handle the stops that need a person, and report clearly. `docs/deploy-aws.md` has the full
background (architecture, costs, troubleshooting).

**Current mode:** plain HTTP at the load balancer's address, no domain; sign-in via Supabase. The user
chose this knowingly for a single family account and plans to add a domain + HTTPS later. Don't argue
it again on each deploy; one short reminder in the final report is enough.

| Script | What it does | Changes AWS? |
|---|---|---|
| `deploy/aws/up.sh --preflight` | Checks tools, AWS sign-in, config, Supabase signing keys, secrets | No |
| `deploy/aws/up.sh` | Deploy or update to the latest `main` of every service; migrations + qbank sync; verifies | Yes, billed resources |
| `deploy/aws/up.sh --skip-jobs` | Same, without migrations / qbank sync (e.g. scaling only) | Yes |
| `deploy/aws/status.sh` | Stack state, ECS services, database, address, API health | No |
| `deploy/aws/run-job.sh migrate\|qbank-sync` | One job (export `STACK`, `AWS_REGION` from config.env first) | Yes, data |
| `deploy/aws/down.sh` | Prints the teardown plan only | No |
| `deploy/aws/down.sh --confirm <stack> [--delete-secrets]` | Deletes the stack (DB snapshot kept) | Yes, destructive |

`up.sh` exit codes: `0` done, `1` failed, `2` setup missing (message says what),
`4` the Anthropic API key must be entered by the user.

## Rules

- **Never tear down unless the user asks in this conversation** ("tear it down", "destroy", "take it
  down", "delete the stack"). Deploy/fix/redeploy requests are never permission to delete. Before
  `down.sh --confirm`, run `down.sh` without it, show the plan, and get a clear yes. Ask separately before
  adding `--delete-secrets`; default to keeping them.
- **Before the first deploy (no stack yet), confirm the cost**: about US$90–110/month with one task per
  service (config.env default), stopping when torn down. Updates to an existing stack need no new
  confirmation.
- **Never handle secrets.** Don't ask for the Anthropic key, AWS keys or passwords in chat, and don't put
  them in files or command lines. On exit code 4, ask the user to run `deploy/aws/create-secrets.sh` in
  their own terminal (hidden prompt), then re-run `up.sh`. `aws configure sso` / `aws sso login` and
  `gh auth login` are also the user's to run.
- The Supabase URL and anon key are public; the user may paste them in chat.
- Never commit `deploy/aws/config.env` or anything in `.secrets/` (both git-ignored).
- `up.sh` takes 20–30 minutes on first create, `down.sh` 10–20: run them with `run_in_background: true`
  and wait for the completion notification; don't poll.
- The images come from each repo's `main` on GHCR. If a change needed for the deploy is still on a
  branch or open PR, say so before deploying.

## Deploy

1. **Config.** If `deploy/aws/config.env` doesn't exist, copy `config.example.env` and ask for what you
   can't know: AWS region (suggest `ap-south-1`), Supabase project URL and anon key. If the user has no
   Supabase project yet, walk them through `docs/deploy-aws.md` step 2 (free project, copy URL and anon
   key, asymmetric JWT keys on).
2. **Preflight:** `deploy/aws/up.sh --preflight`. Fix what it reports:
   - no AWS credentials → user runs `aws configure sso` then `aws sso login` (or `aws configure`).
   - old AWS CLI → suggest `brew upgrade awscli`.
   - "No signing keys" → Supabase → Project Settings → JWT Keys → migrate to asymmetric keys.
   - missing secrets → fine; `up.sh` creates the service keys.
3. **Cost check** if the stack doesn't exist yet (see Rules).
4. **Deploy:** `deploy/aws/up.sh` in the background. Then by exit code:
   - `4`: the user runs `deploy/aws/create-secrets.sh` in a terminal; re-run `up.sh`.
   - `1`: read the reasons it printed. For ECS task problems: `aws logs tail /<stack>/<service> --since 30m`.
     Fix it if it's our code or config, otherwise explain. A stack left in `ROLLBACK_COMPLETE` by a failed
     first create must be deleted before retrying: that's a teardown, so ask first.
   - `0`: report the address. On the first deploy (or if the address changed), tell the user to set
     Supabase → Authentication → URL Configuration: Site URL `http://<address>` and Redirect URL
     `http://<address>/**`. Without it, sign-in links won't come back to the app.
5. Optional: making an account `admin` or `parent` is a SQL update in Supabase (docs step 6).

## Status

`deploy/aws/status.sh`, then summarize: stack state, each service's running/desired count, database,
address, API health. If nothing is deployed, mention leftover snapshots or secrets it lists (small cost).

## Update and scale

- Everything to the latest `main`: `deploy/aws/up.sh`. Only changed images roll.
- `up.sh` runs migrations *after* the services update. If the new `data` image needs a new migration to
  start, run `run-job.sh migrate` first, then `up.sh`.
- Scaling: edit the `*_COUNT`, `MAX_TASKS_PER_SERVICE`, `DB_*` values in config.env, then
  `up.sh --skip-jobs`. Bigger counts cost more: say roughly how much (≈ US$9/month per extra task).

## Tear down (only when asked)

1. `deploy/aws/down.sh` (no flags); show the plan: what's deleted, that a final DB snapshot is kept, that
   secrets are kept unless they say otherwise, that Supabase accounts are untouched.
2. On a clear yes: `deploy/aws/down.sh --confirm <STACK>` (plus `--delete-secrets` only if asked) in the
   background.
3. Report what was deleted and what remains (snapshot id and how to delete it, secrets). Deleting the
   snapshot is permanent data loss: only on a separate explicit request, after confirming the id.

## Adding a domain and HTTPS (when the user has bought one)

Not built yet; `docs/deploy-aws.md` → "Adding a domain and HTTPS later" lists the changes: an ACM
certificate in the stack's region, an HTTPS listener on the load balancer with the same `/v1/*` routing,
HTTP redirecting to HTTPS, port 443 open, DNS pointing at the load balancer, and Supabase URLs switched
to `https://<domain>`. Implement them in the template and `up.sh` (certificate request + validation,
optional Route 53 records), lint with cfn-lint, and update this skill and the guide.
