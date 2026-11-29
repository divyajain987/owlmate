# Deploying OwlMate to AWS

This guide deploys every OwlMate component into your own AWS account with one CloudFormation
stack ([`deploy/aws/owlmate-stack.yaml`](../deploy/aws/owlmate-stack.yaml)) and two helper
scripts. Expect about an hour the first time, most of it waiting for AWS.

## What you get

```
                    Internet
                       │  HTTPS (ACM certificate)
              ┌────────▼─────────┐
              │ Application Load │  app.<domain> → web
              │ Balancer         │  api.<domain> → gateway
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
```

| Component | AWS service | Scales by |
|---|---|---|
| owlmate-web | ECS Fargate service behind the ALB | CPU autoscaling, 1 → 6 tasks |
| owlmate-gateway | ECS Fargate service behind the ALB | CPU autoscaling, 2 → 6 tasks |
| owlmate-data | ECS Fargate service, private, `data.owlmate.internal` | CPU autoscaling, 2 → 6 tasks |
| owlmate-ai | ECS Fargate service, private, `ai.owlmate.internal` | CPU autoscaling, 1 → 6 tasks |
| owlmate-db | One-off ECS task (`run-job.sh migrate`) | n/a |
| owlmate-qbank | One-off ECS task (`run-job.sh qbank-sync`) | n/a |
| Database | RDS PostgreSQL 17, `db.t4g.micro`, 20 GB gp3, encrypted | Change `DbInstanceClass` / `DbMultiAz` |
| Secrets | AWS Secrets Manager (keys, DB password, Anthropic key) | n/a |
| Logs | CloudWatch Logs, `/owlmate/<service>`, 30-day retention | n/a |

**Security, briefly:**
- **Public:** only the load balancer is public. Every task runs in private subnets with no public IP.
- **Network:** each security group accepts traffic only from that service's callers. For example, only
  gateway can reach ai, and only data and the migration job can reach the database.
- **Service identity:** every internal call also carries a 60-second token signed by the caller's own
  key, as described in [architecture.md](architecture.md).
- **Database:** encrypted at rest. Connections use TLS with full certificate verification against the
  RDS CA bundle.
- **Secrets:** stored in Secrets Manager. Each task receives only its own secrets, injected at start,
  and the tasks have no other AWS permissions.

**Approximate cost** with the defaults: **US$120–160 per month**. That's roughly $60 for Fargate
(6 tasks), $33 plus data transfer for the NAT gateway, about $20 for the load balancer, about $15 for
RDS, plus Secrets Manager and logs. Lower the task counts to 1 each for a test environment. Prices vary
by region, so check the [AWS Pricing Calculator](https://calculator.aws/) for yours.

---

## Step 1 — Prerequisites

You need:

- An AWS account and a user or SSO role with administrator access.
- A domain you control, e.g. `owlmate.in`. You'll use two names: `app.owlmate.in` and `api.owlmate.in`.
- A [Supabase](https://supabase.com) project, used for user sign-in only. The data lives in RDS.
- An [Anthropic API key](https://console.anthropic.com).
- On your Mac: the AWS CLI v2 (recent), the GitHub CLI (`gh`, already signed in), Node 22+, and
  this repo cloned.

Update the AWS CLI. The installed 2.2.x is from 2021:

```bash
brew install awscli
```

```bash
aws --version
```

Sign in. With IAM Identity Center (SSO), which is recommended:

```bash
aws configure sso
```

Or with an access key for an IAM user:

```bash
aws configure
```

Pick a region and use it for every step. This guide uses Mumbai:

```bash
export AWS_REGION=ap-south-1
```

```bash
aws sts get-caller-identity
```

The last command should print your account ID. Set your domain names once for the commands below:

```bash
export APP_DOMAIN=app.owlmate.in API_DOMAIN=api.owlmate.in
```

## Step 2 — Configure Supabase (user sign-in)

1. In the Supabase dashboard, open your project → **Project Settings → API**. Note the **Project URL**
   (`https://<ref>.supabase.co`) and the **anon public** key.
2. Open **Project Settings → JWT Keys**. Make sure the project signs tokens with **asymmetric JWT
   signing keys** (ECC or RSA); if it still uses only the legacy shared secret, follow the prompt
   there to migrate. The gateway verifies sessions against
   `https://<ref>.supabase.co/auth/v1/.well-known/jwks.json`. Open that URL in a browser and check
   that it lists at least one key.
3. Open **Authentication → URL Configuration**. Set **Site URL** to `https://app.owlmate.in` and add
   `https://app.owlmate.in/**` to **Redirect URLs**, so the email sign-in links return to your app.

```bash
export SUPABASE_URL=https://<ref>.supabase.co SUPABASE_ANON_KEY=<anon-key>
```

## Step 3 — Request the HTTPS certificate

Request one certificate in **the same region** as the stack, covering both names:

```bash
CERT_ARN=$(aws acm request-certificate --domain-name "$APP_DOMAIN" --subject-alternative-names "$API_DOMAIN" --validation-method DNS --query CertificateArn --output text); echo "$CERT_ARN"
```

Show the DNS records ACM needs to see:

```bash
aws acm describe-certificate --certificate-arn "$CERT_ARN" --query "Certificate.DomainValidationOptions[].ResourceRecord" --output table
```

- **Domain in Route 53:** open the certificate in the ACM console and click **Create records in
  Route 53**.
- **Domain elsewhere** (GoDaddy, Namecheap, Cloudflare…): add each `CNAME` from the table at your DNS provider.

Then wait until it says *Issued*. This usually takes a few minutes, up to an hour:

```bash
aws acm wait certificate-validated --certificate-arn "$CERT_ARN" && echo issued
```

If your domain is in Route 53, note its hosted zone ID. The stack will then create the `app` and `api`
records for you:

```bash
export HOSTED_ZONE_ID=$(aws route53 list-hosted-zones-by-name --dns-name owlmate.in --query "HostedZones[0].Id" --output text | sed 's#/hostedzone/##'); echo "$HOSTED_ZONE_ID"
```

Otherwise:

```bash
export HOSTED_ZONE_ID=
```

## Step 4 — Build the web image for your domains

The web app's public settings are compiled into its image, so set them on the `owlmate-web` repo
and rebuild it once:

```bash
gh variable set NEXT_PUBLIC_GATEWAY_URL -R divyajain987/owlmate-web --body "https://$API_DOMAIN"
```

```bash
gh variable set NEXT_PUBLIC_SUPABASE_URL -R divyajain987/owlmate-web --body "$SUPABASE_URL"
```

```bash
gh variable set NEXT_PUBLIC_SUPABASE_ANON_KEY -R divyajain987/owlmate-web --body "$SUPABASE_ANON_KEY"
```

```bash
gh workflow run ci.yml -R divyajain987/owlmate-web --ref main
```

The anon key is meant to be public; it's safe in the browser. Wait for the run to go green:

```bash
gh run watch -R divyajain987/owlmate-web $(gh run list -R divyajain987/owlmate-web -L 1 --json databaseId -q '.[0].databaseId')
```

Also check that the latest CI run on `main` is green for every other service repo. The images the
stack deploys come from those runs:

```bash
for r in owlmate-db owlmate-data owlmate-ai owlmate-gateway owlmate-qbank owlmate-web; do echo "$r: $(gh run list -R divyajain987/$r -b main -L 1 --json conclusion -q '.[0].conclusion')"; done
```

## Step 5 — Generate service keys and store all secrets

From the root of this repo, generate one keypair per service. Skip this if `.secrets/` already exists
from local development and you're happy to reuse those keys; for production, fresh keys are better:

```bash
node scripts/gen-service-keys.mjs --force
```

Store them, plus your Anthropic key (you'll be prompted; input is hidden), in Secrets Manager:

```bash
deploy/aws/create-secrets.sh
```

This writes the five secret ARNs to `.secrets/aws-secret-arns.env`, which git ignores. The private keys
never leave your machine except into Secrets Manager.

## Step 6 — Deploy the stack

Pin each service to the exact commit you tested rather than `latest`, so a later push can't change
what's running:

```bash
for r in db data ai gateway qbank web; do export TAG_${r}=$(gh api repos/divyajain987/owlmate-$r/commits/main -q .sha); done
```

Then deploy. The first run takes about **20–30 minutes**, mostly RDS:

```bash
aws cloudformation deploy \
  --stack-name owlmate \
  --template-file deploy/aws/owlmate-stack.yaml \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides \
    AppDomain="$APP_DOMAIN" ApiDomain="$API_DOMAIN" \
    CertificateArn="$CERT_ARN" HostedZoneId="$HOSTED_ZONE_ID" \
    SupabaseUrl="$SUPABASE_URL" SupabaseJwksUrl="$SUPABASE_URL/auth/v1/.well-known/jwks.json" \
    WebImage="ghcr.io/divyajain987/owlmate-web:$TAG_web" \
    GatewayImage="ghcr.io/divyajain987/owlmate-gateway:$TAG_gateway" \
    DataImage="ghcr.io/divyajain987/owlmate-data:$TAG_data" \
    AiImage="ghcr.io/divyajain987/owlmate-ai:$TAG_ai" \
    DbImage="ghcr.io/divyajain987/owlmate-db:$TAG_db" \
    QbankImage="ghcr.io/divyajain987/owlmate-qbank:$TAG_qbank" \
    $(cat .secrets/aws-secret-arns.env)
```

To see what was created, open **CloudFormation → owlmate → Outputs** in the console, or run:

```bash
aws cloudformation describe-stacks --stack-name owlmate --query "Stacks[0].Outputs" --output table
```

If the deploy fails, open **CloudFormation → owlmate → Events**; the first red row says why. The usual
causes are in [Troubleshooting](#troubleshooting).

## Step 7 — Point DNS at the load balancer (only if not using Route 53)

If you passed a `HostedZoneId`, this is already done. Otherwise, at your DNS provider create two
**CNAME** records, `app` and `api`, both pointing at the `LoadBalancerDns` output.

## Step 8 — Create the database schema

```bash
deploy/aws/run-job.sh migrate
```

You should see `Applied: 20261129000001_init.sql` and `✓ migrate succeeded`. Run this again before
deploying any `owlmate-data` version that needs a newer schema.

## Step 9 — Load the question bank

```bash
deploy/aws/run-job.sh qbank-sync
```

You should see `✓ 13 questions valid`, then `✓ 13 questions synced`. Run it again whenever questions
are merged into `owlmate-qbank` (after pinning `QbankImage` to the new commit, see
[Deploying a new version](#deploying-a-new-version-of-one-service)).

## Step 10 — Check it works

```bash
curl -s https://$API_DOMAIN/healthz
```

```bash
curl -s "https://$API_DOMAIN/v1/questions?grade=6&subject=social-science&chapter=8" | head -c 300; echo
```

The first should print `{"status":"ok"}`. The second should list questions, with no `correct_answer`
fields. Then open `https://app.owlmate.in/practice`, sign in with your email, answer an MCQ and a
short-answer question. The short answer goes through `owlmate-ai`, so it also checks your Anthropic key.

Logs for any service:

```bash
aws logs tail /owlmate/gateway --follow
```

## Step 11 — Make yourself an admin

Roles come from Supabase `app_metadata`, which users can't edit themselves. After signing in once, run
this in **Supabase → SQL Editor**:

```sql
update auth.users
set raw_app_meta_data = raw_app_meta_data || '{"role": "admin"}'
where email = 'you@example.com';
```

Use `"parent"` instead of `"admin"` for parent accounts. The change applies from your next sign-in.

---

## Running it day to day

### Deploying a new version of one service

Each service deploys on its own. Merge to that repo's `main`, wait for its CI, then update only its
image. Every other parameter keeps its current value:

```bash
aws cloudformation deploy --stack-name owlmate --template-file deploy/aws/owlmate-stack.yaml --capabilities CAPABILITY_IAM --parameter-overrides GatewayImage="ghcr.io/divyajain987/owlmate-gateway:$(gh api repos/divyajain987/owlmate-gateway/commits/main -q .sha)"
```

ECS does a rolling deploy: new tasks must pass health checks before old ones stop, and a failing deploy
rolls back automatically (deployment circuit breaker).

For a change that spans services, deploy in this order: `DbImage` then `run-job.sh migrate`, then
data, then ai and gateway, then web. Keep schema and API changes backward compatible (add, don't rename).

### Scaling

- **Automatic:** each service keeps its average CPU near 60%, between its count and `MaxTasksPerService`.
- **Change the floor or ceiling:** redeploy with `--parameter-overrides GatewayCount=4 MaxTasksPerService=10`.
- **Bigger database:** `DbInstanceClass=db.t4g.small` (or larger) and `DbMultiAz=true` for a standby in a
  second zone. RDS applies this with a short restart.
- **Connection limit:** keep `PG_POOL_MAX` (10) × data task count below the database's connection limit
  (about 80 on `db.t4g.micro`).

### Rotating a service key

Follow [architecture.md → Generating and rotating keys](architecture.md#generating-and-rotating-keys).
On AWS, step 2 means putting `{"gateway": ["<old>", "<new>"]}` into the callee's trusted-keys secret,
then forcing a new deployment so tasks pick it up:

```bash
aws ecs update-service --cluster owlmate --service data --force-new-deployment
```

### Backups and restore

RDS keeps automated backups for 7 days (point-in-time restore from the RDS console). Deleting the
stack keeps a final snapshot (`DeletionPolicy: Snapshot`), and deletion protection is on.

### Tearing it all down

Turn off deletion protection, then delete the stack. A final database snapshot is kept:

```bash
aws rds modify-db-instance --db-instance-identifier $(aws cloudformation describe-stack-resource --stack-name owlmate --logical-resource-id Database --query StackResourceDetail.PhysicalResourceId --output text) --no-deletion-protection --apply-immediately
```

```bash
aws cloudformation delete-stack --stack-name owlmate
```

The five secrets from Step 5 aren't part of the stack. Delete them in Secrets Manager if you no
longer need them.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Stack fails on `HttpsListener` | Certificate not issued yet, or in another region | Finish Step 3 in the same region, then redeploy |
| Stack fails on `Database` with an engine version error | That Postgres minor version isn't offered in your region | `aws rds describe-db-engine-versions --engine postgres --query "DBEngineVersions[].EngineVersion"`, and update `EngineVersion` in the template |
| A service is stuck at 0 running tasks / `CannotPullContainerError` | Image tag doesn't exist, or no outbound internet | Check the tag with `gh run list`; the NAT gateway must exist |
| `ResourceInitializationError: unable to pull secrets` | Wrong secret ARN, or secret in another region | Re-run `create-secrets.sh` in the stack's region and redeploy |
| Gateway returns 401 for signed-in users | JWKS URL wrong, or the project still uses the legacy JWT secret | Recheck Step 2.2 |
| Browser shows a CORS error | Web image built with a different API URL | Recheck Step 4 and rebuild the web image |
| Short answers return "ai service unavailable" | Missing or invalid Anthropic key | `aws logs tail /owlmate/ai`, fix the secret, then force a new deployment of `ai` |
| `migrate` fails with a certificate error | Old `owlmate-db` image without the RDS CA bundle | Pin `DbImage` to the latest `main` commit and redeploy |

Further reading for each AWS service: [ECS on Fargate](https://docs.aws.amazon.com/AmazonECS/latest/developerguide/AWS_Fargate.html),
[RDS for PostgreSQL](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/CHAP_PostgreSQL.html),
[ACM DNS validation](https://docs.aws.amazon.com/acm/latest/userguide/dns-validation.html).
