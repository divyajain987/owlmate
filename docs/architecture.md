# OwlMate architecture

OwlMate runs as separate services. Each one lives in its own repository and has its own CI and
container image, and each can be deployed and scaled on its own.

```mermaid
flowchart LR
  browser([Browser])
  supa[(Supabase Auth)]

  subgraph public[Public internet]
    web[owlmate-web<br/>Next.js]
    gw[owlmate-gateway<br/>public API]
  end

  subgraph private[Private network]
    data[owlmate-data<br/>data layer]
    ai[owlmate-ai<br/>Claude calls]
    pg[(Postgres)]
    migrate[[owlmate-db<br/>migration job]]
    sync[[owlmate-qbank<br/>sync job]]
  end

  anthropic[(Anthropic API)]

  browser --> web
  browser -- sign in --> supa
  browser -- "HTTPS + user JWT" --> gw
  gw -- "service JWT (aud=data)" --> data
  gw -- "service JWT (aud=ai)" --> ai
  sync -- "service JWT (aud=data)" --> data
  data --> pg
  migrate -- DDL --> pg
  ai --> anthropic
```

## Services

| Repo | Role | Runtime | Shape | Talks to | Secrets it holds |
|---|---|---|---|---|---|
| [owlmate-web](https://github.com/divyajain987/owlmate-web) | UI | Next.js 16 | Long-running, public | gateway | none (all public config) |
| [owlmate-gateway](https://github.com/divyajain987/owlmate-gateway) | Public API: user auth, rate limits, orchestration | Node 22 / Express 5 | Long-running, public | data, ai | its own private key |
| [owlmate-data](https://github.com/divyajain987/owlmate-data) | Data layer: the only service with DB access | Node 22 / Express 5 / pg | Long-running, private | Postgres | `DATABASE_URL`, trusted public keys |
| [owlmate-ai](https://github.com/divyajain987/owlmate-ai) | Answer evaluation, question drafting | Python 3.13 / FastAPI | Long-running, private | Anthropic API | `ANTHROPIC_API_KEY`, trusted public keys |
| [owlmate-db](https://github.com/divyajain987/owlmate-db) | Versioned schema (dbmate migrations) | dbmate | One-shot job | Postgres | `DATABASE_URL` (DDL role) |
| [owlmate-qbank](https://github.com/divyajain987/owlmate-qbank) | Question bank data and sync job | Node 22 | One-shot job | data | its own private key |
| **owlmate** (this repo) | Docs, key generation, local compose, smoke test | n/a | n/a | n/a | n/a |

### Why these boundaries

- **Data access in one place.** Only `owlmate-data` holds database credentials, so a compromised gateway or AI
  service can't run arbitrary SQL. It can only make the API calls its policy allows.
- **Schema versioned apart from code.** `owlmate-db` migrations run as their own job, so the schema can move
  ahead of the code that uses it (expand → deploy → contract) and either side can be rolled back alone.
- **AI isolated.** LLM calls are slow, bursty and expensive, so `owlmate-ai` scales on its own and is the only
  holder of the Anthropic key. It has no database access: the gateway sends it exactly what it needs.
- **Content kept apart from code.** Teachers and parents contribute questions to `owlmate-qbank` without
  touching application code. Its CI validates every PR.

## Secure service-to-service communication

1. **Network.** Only `owlmate-web` and `owlmate-gateway` get public domains. `owlmate-data`, `owlmate-ai` and
   Postgres live on the platform's private network (Railway private networking, which runs over WireGuard, or a
   VPC). `docker-compose.yml` mirrors this with an `internal: true` network.
2. **Identity: one keypair per service.** Each calling service signs every request with its own ES256
   private key (`SERVICE_PRIVATE_KEY_B64`). The JWT carries `iss` (caller), `aud` (callee), `iat`/`exp`
   (60-second lifetime), `jti`, and the end user's `sub` and `role` when acting for a user.
3. **Verification.** Each callee holds only the **public** keys of the callers it trusts
   (`TRUSTED_SERVICE_KEYS`). It rejects tokens with an unknown issuer, a bad signature, the wrong audience,
   `alg: none`, or an expired or over-age timestamp. A token minted for `ai` can't be replayed against `data`.
4. **Authorization: least privilege.** Each callee keeps an explicit policy of which caller may use which
   scope (see `owlmate-data/src/auth.ts`): `qbank` can only write questions, and only `gateway` can read
   answers or record attempts. Row-level rules (a parent sees only their own children) use the end-user
   identity inside the signed token, which only the gateway can produce.
5. **Transport.** Use HTTPS for every hop that leaves a private network. On Railway, internal traffic stays on
   the encrypted private network. On Kubernetes, add a service mesh (Linkerd or Istio) for mTLS on top of
   the tokens.
6. **Users.** The gateway verifies Supabase access tokens against the project's JWKS. The role comes from
   `app_metadata.role`, which users can't edit.

### Generating and rotating keys

```bash
node scripts/gen-service-keys.mjs          # writes .secrets/<service>.env (git-ignored)
```

Copy each file's values into that service's secrets on your host. To rotate a caller's key without downtime:

1. Generate a new keypair for the caller.
2. Add the new public key next to the old one on each callee: `{"gateway": ["<old>", "<new>"]}`. Deploy the callees.
3. Switch the caller to the new private key and deploy it.
4. Remove the old public key from the callees.

## Scaling

| Service | How it scales | Watch out for |
|---|---|---|
| web | Vercel (automatic) or container replicas | Nothing: static pages plus client-side calls |
| gateway | Horizontal replicas behind the load balancer | Rate limits are per replica in memory; move to Redis at scale |
| data | Horizontal replicas | `PG_POOL_MAX × replicas` must stay under Postgres's connection limit. Use Supabase's pooler (port 6543) |
| ai | Horizontal replicas, `WEB_CONCURRENCY` workers each | Anthropic rate limits and cost; the gateway caps attempts at 30/min per student |
| db, qbank | One-shot jobs | Run `db` before deploying a `data` version that needs the new schema |

Every long-running service is stateless, exposes `/healthz` (liveness), and drains in-flight requests on
`SIGTERM`, so rolling deploys drop nothing. `owlmate-data` also has `/readyz`, which checks the database.

## Deploying

Each repo's CI tests every PR and, on `main`, pushes `ghcr.io/divyajain987/<repo>:<sha>` and `:latest`.

- **AWS:** [deploy-aws.md](deploy-aws.md) deploys everything into your own AWS account with one
  CloudFormation stack (ECS Fargate, RDS, ALB, Secrets Manager) and three scripts (`deploy/aws/up.sh`,
  `status.sh`, `down.sh`). For now it serves plain HTTP on the load balancer's address; add a domain and
  HTTPS before opening it to other users.
- **Railway:** each repo also has a `railway.json`, so it can be added to one Railway project as its own service.

Deploy order for a change that spans services (normally you deploy just one):

1. `owlmate-db`: apply additive migrations.
2. `owlmate-data`: support the new fields.
3. `owlmate-ai` / `owlmate-gateway`: start using them.
4. `owlmate-web`.

Contracts between services are plain HTTP + JSON. Keep changes backward compatible (add fields, don't rename
or remove them) so any one service can be deployed without the others.

## Adding a service

1. Create the repo with a Dockerfile, `/healthz`, CI that publishes to GHCR, and `railway.json`.
2. If it calls other services: copy `service-auth.ts` (or `app/auth.py`), add it to `TRUST` in
   `scripts/gen-service-keys.mjs`, and grant it scopes in each callee's policy.
3. Add it to `docker-compose.yml` and to the table above.
