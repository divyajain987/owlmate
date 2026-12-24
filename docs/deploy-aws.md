# Deploying OwlMate to AWS (production cluster)

*For a low-cost single-server setup while testing, see [deploy-test-server.md](deploy-test-server.md)
instead. The two are independent.*

Everything runs in your own AWS account from one CloudFormation stack
([`deploy/aws/owlmate-stack.yaml`](../deploy/aws/owlmate-stack.yaml)), driven by three scripts:

```bash
deploy/aws/up.sh          # deploy or update everything; safe to re-run
deploy/aws/status.sh      # what's running
deploy/aws/down.sh        # tear down (shows the plan first; deletes only with --confirm)
```

In Claude Code, the `owlmate-aws` skill ([.claude/skills/owlmate-aws](../.claude/skills/owlmate-aws/SKILL.md))
runs these for you: ask it to "deploy OwlMate to AWS", "show the AWS status" or "tear down the AWS
deployment". It confirms the cost before the first deploy and tears down only when you ask.

> **Current mode: plain HTTP, no domain.** The app is served at the load balancer's own address, for
> example `http://owlmate-alb-123.ap-south-1.elb.amazonaws.com`. That's enough to try it out with one
> family account, but sign-in links and session tokens cross the internet **unencrypted**. Add a domain
> and HTTPS ([below](#adding-a-domain-and-https-later)) before anyone else uses it.

## What you get

```
                     Internet
                        │  HTTP :80
               ┌────────▼─────────┐
               │ Application Load │  /v1/*  → gateway
               │ Balancer         │  else   → web
               └───┬──────────┬───┘
    public subnets │          │
  ─────────────────┼──────────┼──────────────────────────────────────────
   private subnets │          │
            ┌──────▼──┐  ┌────▼─────┐  signed service JWTs
            │ web     │  │ gateway  ├──────────────┬────────────────┐
            │ (ECS)   │  │ (ECS)    │              │                │
            └─────────┘  └──────────┘     ┌────────▼───────┐  ┌─────▼──────┐
                                          │ data (ECS)     │  │ ai (ECS)   │──► Anthropic API
            one-off ECS tasks:            │ data.owlmate.  │  │ ai.owlmate.│    (via NAT)
            • db-migrate ───────────┐     │ internal:8081  │  │ internal   │
            • qbank-sync ──► data   │     └────────┬───────┘  └────────────┘
                                    │  TLS (verify-full)
                                  ┌─▼────────────▼─┐
                                  │ RDS Postgres 17│  encrypted, private, backups 7 days
                                  └────────────────┘

  Sign-in: Supabase Auth (browser ↔ Supabase over HTTPS; the gateway checks tokens against its JWKS)
```

| Component | AWS service | Scales by |
|---|---|---|
| owlmate-web | ECS Fargate service behind the ALB | CPU autoscaling, `WEB_COUNT` → 6 tasks |
| owlmate-gateway | ECS Fargate service behind the ALB (`/v1/*`) | CPU autoscaling, `GATEWAY_COUNT` → 6 |
| owlmate-data | ECS Fargate service, private, `data.owlmate.internal` | CPU autoscaling, `DATA_COUNT` → 6 |
| owlmate-ai | ECS Fargate service, private, `ai.owlmate.internal` | CPU autoscaling, `AI_COUNT` → 6 |
| owlmate-db | One-off ECS task (`run-job.sh migrate`) | n/a |
| owlmate-qbank | One-off ECS task (`run-job.sh qbank-sync`) | n/a |
| Database | RDS PostgreSQL 17, `db.t4g.micro`, 20 GB gp3, encrypted | `DB_INSTANCE_CLASS` / `DB_MULTI_AZ` |
| Secrets | AWS Secrets Manager (service keys, DB password, Anthropic key) | n/a |
| Logs | CloudWatch Logs, `/owlmate/<service>`, 30-day retention | n/a |

The web app and the API share one address, so there's no CORS to configure. The web app reads its
settings (`SUPABASE_URL`, `SUPABASE_ANON_KEY`, `GATEWAY_URL`) when it starts, so the same image works at
any address.

**Security, briefly:**
- **Public:** only the load balancer. Every task runs in private subnets with no public IP.
- **Network:** each security group accepts traffic only from that service's callers: only gateway can
  reach ai, and only data and the migration job can reach the database.
- **Service identity:** every internal call carries a 60-second token signed by the caller's own key
  ([architecture.md](architecture.md)).
- **Database:** encrypted at rest; connections use TLS with full certificate verification.
- **Secrets:** in Secrets Manager. Each task receives only its own, and has no other AWS permissions.
- **Gap for now:** browser ↔ load balancer is plain HTTP.

**Approximate cost** with one task per service (the config.env default): **about US$90–110 a month**:
roughly $35 for Fargate, $33 plus data transfer for the NAT gateway, about $20 for the load balancer,
about $15 for RDS, plus Secrets Manager and logs. The money stops when you tear it down, except a few
cents a month for the kept database snapshot and secrets. Check the
[AWS Pricing Calculator](https://calculator.aws/) for your region.

---

## First deploy

### 1. Tools and AWS sign-in

New to AWS? Do [aws-account-setup.md](aws-account-setup.md) first; it sets up the account and the
`owlmate` CLI profile that the scripts use.

```bash
brew install awscli gh node     # or: brew upgrade awscli  (needs AWS CLI v2.13+)
```

```bash
gh auth login
```

```bash
aws configure sso               # or: aws configure, with an IAM user's access key
```

The AWS identity needs rights to create everything in the stack (an administrator, for a personal
account). Pick the region once in `config.env`, for example `ap-south-1` (Mumbai).

### 2. Supabase project (sign-in)

1. Create a free project at [supabase.com](https://supabase.com) (any region; Mumbai is closest to India).
2. **Project Settings → API** (or **Connect**): copy the **Project URL** and the **anon / publishable** key.
   Both are public by design.
3. **Project Settings → JWT Keys**: make sure the project signs tokens with **asymmetric keys** (ECC).
   New projects do; older ones show a button to migrate. `up.sh` checks this.
4. **Authentication → Sign In / Providers**: keep **Email** enabled (sign-in is by emailed magic link).

The redirect URL is set after the first deploy, once the address exists (step 5).

### 3. Settings

```bash
cp deploy/aws/config.example.env deploy/aws/config.env
```

Fill in `AWS_REGION`, `SUPABASE_URL` and `SUPABASE_ANON_KEY`. The file is git-ignored.

### 4. Deploy

```bash
deploy/aws/up.sh --preflight    # checks tools, AWS sign-in, Supabase keys, secrets; changes nothing
```

```bash
deploy/aws/up.sh
```

`up.sh` generates the service keys (`scripts/gen-service-keys.mjs`) and stores them in Secrets Manager.
The first time, it stops and asks you to enter the Anthropic API key at a hidden prompt:

```bash
deploy/aws/create-secrets.sh
```

Then run `up.sh` again. It picks the latest `main` image of every service, creates the stack (20–30
minutes, most of it the database), runs the database migrations and the question bank sync, checks the
app and API, and prints the address.

### 5. Point Supabase at the app

In Supabase → **Authentication → URL Configuration**, using the address `up.sh` printed:

- **Site URL:** `http://<load-balancer-address>`
- **Redirect URLs:** add `http://<load-balancer-address>/**`

Open the address, go to **Practice**, and sign in with your email.

### 6. Roles (optional)

Everyone is a `student` by default. Roles live in Supabase `app_metadata`, which users can't edit.
After signing in once, in **Supabase → SQL Editor**:

```sql
update auth.users
set raw_app_meta_data = raw_app_meta_data || '{"role": "admin"}'
where email = 'you@example.com';
```

Use `"parent"` for parent accounts. It applies from the next sign-in.

---

## Day to day

- **Update everything to the latest `main`:** `deploy/aws/up.sh`. Only services whose image changed roll.
  ECS starts new tasks, waits for health checks, then stops the old ones; a failing deploy rolls back.
- **A new migration that the new `data` image needs first:** run it before the update:
  `STACK=owlmate AWS_REGION=ap-south-1 deploy/aws/run-job.sh migrate`, then `up.sh`.
- **Scaling:** change the `*_COUNT` / `MAX_TASKS_PER_SERVICE` / `DB_*` values in `config.env` and run
  `deploy/aws/up.sh --skip-jobs`. Each service also autoscales on CPU (target 60%). Keep `PG_POOL_MAX`
  (10) × data tasks under the database's connection limit (about 80 on `db.t4g.micro`).
- **Rotating a service key:** see [architecture.md](architecture.md#generating-and-rotating-keys). On AWS,
  update the callee's trusted-keys secret, then
  `aws ecs update-service --cluster owlmate --service data --force-new-deployment`.
- **Backups:** RDS keeps automated backups for 7 days (point-in-time restore in the RDS console).

## Tearing it down

```bash
deploy/aws/down.sh                    # prints exactly what would be deleted; deletes nothing
```

```bash
deploy/aws/down.sh --confirm owlmate  # deletes the stack
```

It turns off the database's deletion protection, deletes the stack and waits. A **final database
snapshot is always kept**, so you can restore later; delete it in the RDS console (or with
`aws rds delete-db-snapshot`) when you no longer need the data. The five secrets are kept too, so the
next `up.sh` doesn't ask for the Anthropic key again; add `--delete-secrets` to schedule them for
deletion (recoverable for 7 days, and `up.sh` restores them if you redeploy within that time).
Supabase accounts are untouched.

## Adding a domain and HTTPS later

When you buy a domain, the change is small and the app keeps working at the same time:

1. Request an ACM certificate for it in the stack's region (DNS validation; automatic in Route 53).
2. Add an HTTPS listener (port 443, the certificate) with the same two routes, and change the HTTP
   listener to redirect to HTTPS; open 443 in the load balancer's security group.
3. Point the domain at the load balancer (Route 53 alias or a CNAME).
4. In Supabase, change the Site URL and redirect URL to `https://<domain>`.

Ask the `owlmate-aws` skill to "add my domain and HTTPS" and it will make these changes to the stack and
scripts.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `up.sh` stops at "No signing keys" | The Supabase project still uses the legacy shared JWT secret | Supabase → Project Settings → JWT Keys → migrate to asymmetric keys |
| Stack fails on `Database` with an engine version error | Rare: version listing changed mid-deploy | Re-run `up.sh` after deleting the failed stack (`down.sh`) |
| A service is stuck at 0 running tasks / `CannotPullContainerError` | Image tag doesn't exist yet | Wait for that repo's CI on `main` (`gh run list -R divyajain987/<repo>`) and re-run |
| `ResourceInitializationError: unable to pull secrets` | Secret missing or in another region | Run `create-secrets.sh` with the stack's `AWS_REGION`, then `up.sh` |
| The magic link opens the wrong address or `localhost` | Supabase URL settings not updated | Step 5 |
| Gateway returns 401 for a signed-in user | Wrong Supabase project in config.env | Recheck `SUPABASE_URL` and re-run `up.sh` |
| Short answers return "ai service unavailable" | Missing or invalid Anthropic key | Run `create-secrets.sh`, then `aws ecs update-service --cluster owlmate --service ai --force-new-deployment` |
| `migrate` fails with a certificate error | Old `owlmate-db` image | Re-run `up.sh` (it pins the latest `main` image) |

Logs: `aws logs tail /owlmate/<web|gateway|data|ai|jobs> --since 30m --follow`.
