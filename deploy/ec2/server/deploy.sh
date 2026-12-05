#!/bin/bash
# Runs ON the EC2 server, as root, sent by deploy/ec2/up.sh through AWS Systems Manager.
# Expects these in the environment (none of them secret): STACK, AWS_REGION, SUPABASE_URL,
# SUPABASE_ANON_KEY, APP_ORIGIN, SITE_ADDRESS, the six *_IMAGE values, and SKIP_JOBS (true/false).
# Secrets are fetched here from Parameter Store under /$STACK/, so they never appear in the command.
set -euo pipefail
umask 077
APP=/opt/owlmate
cd "$APP"

step() { printf '\n== %s\n' "$*"; }

step "Waiting for first-boot setup (Docker, data disk)"
for _ in $(seq 1 90); do
  if [ -f /var/lib/owlmate/.ready ] && docker compose version >/dev/null 2>&1 && systemctl is-active -q docker; then break; fi
  sleep 5
done
[ -f /var/lib/owlmate/.ready ] || { echo "First-boot setup didn't finish; see /var/log/cloud-init-output.log" >&2; exit 1; }
docker compose version

step "Secrets from Parameter Store (/$STACK/)"
mkdir -p secrets
param() { aws ssm get-parameter --region "$AWS_REGION" --name "/$STACK/$1" --with-decryption --query Parameter.Value --output text; }
for svc in gateway data ai qbank; do
  param "env/$svc" > "secrets/$svc.env"
done
printf '\nANTHROPIC_API_KEY=%s\n' "$(param anthropic-api-key)" >> secrets/ai.env
echo "4 service key files and the Anthropic key written to $APP/secrets (root only)"

# The database password is generated once on the data disk, so it lives as long as the data.
if [ ! -s /var/lib/owlmate/pg-password ]; then
  openssl rand -hex 24 > /var/lib/owlmate/pg-password
fi

cat > app.env <<EOF
PG_PASSWORD=$(cat /var/lib/owlmate/pg-password)
SUPABASE_URL=$SUPABASE_URL
SUPABASE_JWKS_URL=$SUPABASE_URL/auth/v1/.well-known/jwks.json
SUPABASE_ANON_KEY=$SUPABASE_ANON_KEY
APP_ORIGIN=$APP_ORIGIN
SITE_ADDRESS=$SITE_ADDRESS
WEB_IMAGE=$WEB_IMAGE
GATEWAY_IMAGE=$GATEWAY_IMAGE
DATA_IMAGE=$DATA_IMAGE
AI_IMAGE=$AI_IMAGE
DB_IMAGE=$DB_IMAGE
QBANK_IMAGE=$QBANK_IMAGE
EOF
compose() { docker compose --env-file app.env "$@"; }

step "Pulling images"
compose --profile jobs pull --quiet

step "Starting services"
compose up -d --remove-orphans --wait --wait-timeout 300

if [ "${SKIP_JOBS:-false}" != true ]; then
  step "Database migrations"
  compose run --rm db-migrate
  step "Question bank sync"
  compose run --rm qbank-sync
fi

step "Status"
compose ps --format 'table {{.Service}}\t{{.State}}\t{{.Status}}'
docker image prune -af --filter "until=168h" >/dev/null || true
df -h / /var/lib/owlmate | sed 's/^/  /'
free -m | sed 's/^/  /'
