---
name: owlmate-test-server
description: Deploy, update, check or tear down the OwlMate TEST SERVER — the low-cost single EC2 server that runs the whole stack with Docker Compose over plain HTTP (deploy/ec2). Use when the user asks for the test server, the cheap/small/single-server setup, or (while that is the setup in use) simply to deploy, redeploy, check or tear down OwlMate. Not for the production ECS cluster (that is the owlmate-aws skill). Teardown only on the user's explicit request.
---

# OwlMate test server (deploy/ec2)

One small EC2 server running every OwlMate service with Docker Compose, behind Caddy on port 80. It is
the user's temporary setup for testing with one family login; the production cluster (`deploy/aws`,
`docs/deploy-aws.md`, the `owlmate-aws` skill) is separate. Keep them separate: don't edit production
files or docs for test-server work, and vice versa. Full guide: `docs/deploy-test-server.md`.

The user chose plain HTTP knowingly for now and will add a domain later. Mention it once in a deploy
report, no more.

| Script | What it does | Changes AWS? |
|---|---|---|
| `deploy/ec2/up.sh --preflight` | Checks tools, AWS sign-in, config, Supabase signing keys, secrets | No |
| `deploy/ec2/up.sh` | Creates the server if needed; deploys the latest `main` of every service; migrations + qbank sync; verifies | Yes, about US$20–25/month |
| `deploy/ec2/up.sh --skip-jobs` | Same, without migrations / qbank sync | Yes |
| `deploy/ec2/status.sh [--logs]` | Server, containers, memory/disk, address, API health | No |
| `deploy/ec2/set-secrets.sh` | Stores service keys + Anthropic key in Parameter Store (hidden prompt) | Yes, secrets |
| `deploy/ec2/down.sh` | Prints the teardown plan only | No |
| `deploy/ec2/down.sh --confirm <stack> [--delete-secrets]` | Deletes the server stack (data disk snapshotted first) | Yes, destructive |

`up.sh` exit codes: `0` done, `1` failed, `2` setup missing (message says what),
`4` the Anthropic key must be entered by the user.

## Rules

- **Never tear down unless the user asks in this conversation.** Run `down.sh` without flags first, show
  the plan, get a clear yes, then `down.sh --confirm <STACK>`. Ask separately before `--delete-secrets`.
- **Before the first deploy (no stack yet), confirm the cost:** about US$20–25/month (t3.small, public IP,
  disks), possibly covered by free-tier credits; it stops at teardown except a few cents for the snapshot.
- **Never handle secrets.** Don't ask for the Anthropic key, AWS keys or passwords in chat; don't put
  them in files, commands or SSM command text. On exit code 4, ask the user to run
  `deploy/ec2/set-secrets.sh` in their own terminal, then re-run `up.sh`. AWS (`aws configure sso`,
  `aws sso login`) and GitHub (`gh auth login`) sign-ins are the user's to do.
- The Supabase URL and anon key are public; the user may paste them in chat.
- Never commit `deploy/ec2/config.env` or `.secrets/`.
- `up.sh` takes 5–15 minutes; run it with `run_in_background: true` and wait for the notification.
- Images come from each repo's `main`. If a needed change is still on a branch or open PR, say so first.

## Deploy

1. **Config:** if `deploy/ec2/config.env` is missing, copy `config.example.env` and ask for the AWS region
   (suggest `ap-south-1`), Supabase project URL and anon key. No Supabase project yet → walk through
   `docs/deploy-test-server.md` step 2.
2. **Preflight:** `deploy/ec2/up.sh --preflight`; fix what it reports (AWS sign-in, Supabase JWT keys,
   missing secrets → `set-secrets.sh` in the user's terminal).
3. **Cost check** if the stack doesn't exist yet.
4. **Deploy:** `deploy/ec2/up.sh` in the background. On `1`, read the output (it includes the server-side
   log); `deploy/ec2/status.sh --logs` shows container logs. Fix our code/config if that's the cause.
5. **Report** the address. On the first deploy, or if the address changed, tell the user to set Supabase →
   Authentication → URL Configuration: Site URL `http://<ip>`, Redirect URL `http://<ip>/**`.

## Status, update, size

- Status: `deploy/ec2/status.sh` (add `--logs` when something looks wrong) and summarize.
- Update everything: `deploy/ec2/up.sh`.
- Bigger server: `INSTANCE_TYPE` in config.env, then `up.sh` (restart; data disk and IP stay).
- Domain + HTTPS: the user points an A record at the IP, sets `DOMAIN` in config.env, re-runs `up.sh`;
  then Supabase URLs switch to `https://<domain>`.

## Tear down (only when asked)

1. `deploy/ec2/down.sh` and show its plan: server, IP and network deleted; data disk snapshotted and the
   snapshot kept; secrets kept unless asked; Supabase accounts untouched.
2. On a clear yes: `deploy/ec2/down.sh --confirm <STACK>` (plus `--delete-secrets` only if asked).
3. Report what remains (snapshot id). Deleting the snapshot loses the test data for good: only on a
   separate explicit request, after confirming the id.

## Moving to production

When the user is ready: deploy production with the `owlmate-aws` skill, copy the data
(`pg_dump` on the test server via `aws ssm send-command` / `start-session`, restore into RDS through a
one-off ECS task), switch Supabase URLs, verify, and only then offer to tear down the test server.
