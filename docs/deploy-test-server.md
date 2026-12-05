# OwlMate test server (one EC2 server)

A low-cost way to run the whole OwlMate stack in AWS while testing with a family account: one small
EC2 server runs every service with Docker Compose. It is **temporary by design**. When you're ready for
more users, move to the production cluster in [deploy-aws.md](deploy-aws.md). That setup is separate:
its own stack, scripts and settings. Nothing here changes it.

```bash
deploy/ec2/up.sh          # create the server if needed and deploy the latest main of every service
deploy/ec2/status.sh      # server, containers, address, API health (--logs for recent logs)
deploy/ec2/down.sh        # shows what teardown would delete; deletes only with --confirm
```

In Claude Code, the `owlmate-test-server` skill runs these: "deploy the OwlMate test server", "show the
test server status", "tear down the test server".

> **Plain HTTP for now.** The app is served at the server's public IP, for example `http://13.200.1.2`.
> Sign-in links and session tokens cross the internet unencrypted until you add a domain (see
> [below](#adding-a-domain-and-https)), which on this setup is one line in the settings file.

## What you get

```
             Internet
                │ HTTP :80 (and :443 once a domain is set)
   ┌────────────▼──────────────────────── EC2 server (t3.small) ───────────────┐
   │  ┌────────┐  /v1/*   ┌─────────┐   signed service JWTs   ┌──────┐         │
   │  │ Caddy  ├─────────►│ gateway ├────────────┬───────────►│  ai  │──► Anthropic API
   │  │        │          └─────────┘            │            └──────┘         │
   │  │        │  else    ┌─────────┐       ┌────▼───┐   ┌──────────┐         │
   │  │        ├─────────►│   web   │       │  data  ├──►│ Postgres │         │
   │  └────────┘          └─────────┘       └────────┘   └────┬─────┘         │
   │      jobs on each deploy: db-migrate, qbank-sync         │               │
   └───────────────────────────────────────────────────────────┼───────────────┘
                                                               │
                                              separate encrypted data disk
                                              (snapshotted on teardown)

   Sign-in: Supabase Auth (browser ↔ Supabase over HTTPS; the gateway checks tokens against its JWKS)
```

| Part | How | Notes |
|---|---|---|
| Server | EC2 `t3.small` (2 GB + 2 GB swap), Amazon Linux 2023, fixed public IP | x86 because the images are built for amd64 |
| Services | The same GHCR images as production, pinned to each repo's latest `main` commit | `deploy/ec2/server/compose.yaml` |
| Entry | Caddy on port 80: `/v1/*` → gateway, everything else → web | With a domain set, Caddy adds HTTPS automatically |
| Database | Postgres 17 in a container, data on its own 10 GB encrypted disk | Survives server replacement; snapshot kept on teardown |
| Secrets | Systems Manager Parameter Store (SecureString, free) under `/owlmate-test/` | The server reads them at deploy; they never appear in commands |
| Access | No SSH and no open admin ports. Scripts run commands through Systems Manager | Only ports 80/443 are open |

**Security, briefly:** Postgres, data and ai are on an internal Docker network with no route from
outside. Each service still signs and checks the service-to-service tokens described in
[architecture.md](architecture.md). The database password is generated on the server and stored on the
data disk. The weak spot is plain HTTP, until a domain is added.

**Approximate cost: about US$20–25 a month** in `ap-south-1`: about $16 for the `t3.small` server, $3.60
for the public IP, and about $3 for the two disks. New AWS accounts' free-tier credits may cover it
(Billing → Free Tier / Credits in the AWS console). After teardown, only the data snapshot remains, at a
few cents a month. Anthropic API usage is billed separately.

## First deploy

1. **Tools and sign-in.** `brew upgrade awscli` (CLI v2.13+ recommended), `gh auth login`, then
   `aws configure sso` (or `aws configure`). The AWS identity needs rights to create EC2, IAM roles,
   CloudFormation stacks and SSM parameters; an administrator is simplest for a personal account.
2. **Supabase project.** Create a free one at [supabase.com](https://supabase.com). Copy the **Project URL**
   and the **anon / publishable key** (Project Settings → API). Check that **Project Settings → JWT Keys**
   uses asymmetric (ECC) signing keys; new projects do.
3. **Settings.**
   ```bash
   cp deploy/ec2/config.example.env deploy/ec2/config.env
   ```
   Fill in `AWS_REGION`, `SUPABASE_URL` and `SUPABASE_ANON_KEY`. The file is git-ignored.
4. **Secrets.** Generate the service keys if needed, store them, and type the Anthropic API key at a
   hidden prompt:
   ```bash
   deploy/ec2/set-secrets.sh
   ```
5. **Deploy.**
   ```bash
   deploy/ec2/up.sh --preflight
   ```
   ```bash
   deploy/ec2/up.sh
   ```
   The first run creates the server (3–5 minutes), waits for it to boot, then on the server: pulls the
   images, starts the services, runs the database migrations and the question bank sync. It then checks
   the app and API and prints the address. Later runs only update what changed.
6. **Point Supabase at the app.** Authentication → URL Configuration: **Site URL** `http://<server-ip>`,
   and add `http://<server-ip>/**` to **Redirect URLs**. Then open the address → Practice → sign in.
7. **Roles (optional).** Everyone is a `student`. To make an account `admin` or `parent`, in Supabase →
   SQL Editor:
   ```sql
   update auth.users set raw_app_meta_data = raw_app_meta_data || '{"role": "admin"}' where email = 'you@example.com';
   ```

## Day to day

- **Update to the latest `main` of every service:** `deploy/ec2/up.sh`. Services restart one by one; a
  brief blip is normal on a single server.
- **Look inside:** `deploy/ec2/status.sh --logs`. For an interactive shell on the server (no SSH needed):
  `aws ssm start-session --target <instance-id>` (needs the Session Manager plugin:
  `brew install --cask session-manager-plugin`), then `cd /opt/owlmate && sudo docker compose --env-file app.env ps`.
- **Change the Anthropic key:** `deploy/ec2/set-secrets.sh`, then `deploy/ec2/up.sh --skip-jobs`.
- **Bigger server:** set `INSTANCE_TYPE=t3.medium` in config.env and re-run `up.sh`. The server restarts
  with the new size; the data disk and IP stay.

## Adding a domain and HTTPS

1. Buy a domain and create an **A record** pointing it (or a subdomain such as `app.example.in`) at the
   server's IP.
2. Set `DOMAIN=app.example.in` in `deploy/ec2/config.env` and run `deploy/ec2/up.sh`. Caddy gets a free
   Let's Encrypt certificate, renews it automatically, and redirects HTTP to HTTPS.
3. In Supabase, change the Site URL and redirect URL to `https://app.example.in`.

## Tearing it down

```bash
deploy/ec2/down.sh                         # prints what would be deleted; deletes nothing
```

```bash
deploy/ec2/down.sh --confirm owlmate-test  # deletes the server, IP and network
```

The data disk is **snapshotted before it is deleted**, so the test data (for example your son's progress)
can be restored later. Secrets stay in Parameter Store (free) unless you add `--delete-secrets`. Supabase
accounts are untouched.

## Moving to the production cluster later

The services, images and settings are the same, so the move is mostly data:

1. Deploy production with [deploy-aws.md](deploy-aws.md). It is a separate stack, so both can run side by side.
2. Copy the data while the test server is still up: dump Postgres on the test server
   (`docker compose exec postgres pg_dump -U owlmate owlmate`) and restore it into RDS. Ask the skill to do
   this step when you get there.
3. Point Supabase (and later the domain) at the production address, check it, then tear down the test server.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `up.sh` stops at "No signing keys" | Supabase project uses the legacy shared JWT secret | Supabase → Project Settings → JWT Keys → migrate to asymmetric keys |
| "never came online in Systems Manager" | Server still booting, or no internet route | Re-run `up.sh` after a few minutes; check the instance in the EC2 console |
| "First-boot setup didn't finish" | Docker install or data disk setup failed | `aws ssm start-session`, then `sudo cat /var/log/cloud-init-output.log` |
| Pulling an image fails | That repo's CI hasn't published `main` yet | Wait for CI (`gh run list -R divyajain987/<repo>`), re-run `up.sh` |
| The magic link opens the wrong address | Supabase URL settings | First deploy, step 6 |
| Short answers return "ai service unavailable" | Missing or invalid Anthropic key | `deploy/ec2/set-secrets.sh`, then `deploy/ec2/up.sh --skip-jobs` |
| Server feels slow or containers restart | Out of memory on `t3.micro` | Use `t3.small` or larger |
