#!/usr/bin/env bash
# Deploys (or updates) the whole OwlMate platform in AWS. Safe to re-run: every step checks
# what already exists and only does what's missing.
#
#   deploy/aws/up.sh               # full deploy / update to the latest main of every service
#   deploy/aws/up.sh --preflight   # check tools, credentials, config and secrets; change nothing
#   deploy/aws/up.sh --skip-jobs   # don't run migrations and the question bank sync
#
# Settings come from deploy/aws/config.env (see config.example.env). No domain yet: the app is
# served over plain HTTP at the load balancer's address. Sign-in uses Supabase.
# Exit codes: 0 ok, 1 failed, 2 setup missing,
# 4 Anthropic API key must be entered by a person (run deploy/aws/create-secrets.sh in a terminal).
set -euo pipefail
. "$(dirname "$0")/lib.sh"

PREFLIGHT=false; SKIP_JOBS=false
for a in "$@"; do
  case "$a" in
    --preflight) PREFLIGHT=true ;;
    --skip-jobs) SKIP_JOBS=true ;;
    -h|--help) usage; exit 0 ;;
    *) die $EXIT_CONFIG "Unknown option: $a" ;;
  esac
done

# ---------------------------------------------------------------------------
phase "Preflight"
require_tools aws gh node curl
load_config
require_config SUPABASE_URL SUPABASE_ANON_KEY
case "$SUPABASE_URL" in
  *your-project-ref*) die $EXIT_CONFIG "config.env still has the placeholder SUPABASE_URL. Edit $CONFIG_FILE." ;;
  https://*) ;;
  *) die $EXIT_CONFIG "SUPABASE_URL should look like https://<project-ref>.supabase.co" ;;
esac
AWS_V="$(aws --version 2>&1 | sed -n 's#aws-cli/\([0-9]*\)\.\([0-9]*\).*#\1 \2#p')"
read -r AWS_MAJOR AWS_MINOR <<<"$AWS_V"
[ "${AWS_MAJOR:-0}" -ge 2 ] || die $EXIT_CONFIG "AWS CLI v2 is required (brew install awscli)."
[ "${AWS_MINOR:-0}" -ge 13 ] || warn "AWS CLI $(aws --version | cut -d' ' -f1) is old; 'brew upgrade awscli' is recommended."
gh auth status >/dev/null 2>&1 || die $EXIT_CONFIG "GitHub CLI is not signed in. Run 'gh auth login' yourself."
ok "GitHub CLI signed in"
require_aws_identity
JWKS_URL="$SUPABASE_URL/auth/v1/.well-known/jwks.json"
if curl -fsS --max-time 10 "$JWKS_URL" | grep -q '"kid"'; then
  ok "Supabase signing keys published ($JWKS_URL)"
else
  die $EXIT_CONFIG "No signing keys at $JWKS_URL. In Supabase: Project Settings → JWT Keys → switch to asymmetric (ECC) signing keys."
fi
ok "Stack '$STACK' (status: $(stack_status))"

# ---------------------------------------------------------------------------
phase "Secrets"
missing_secrets=()
for s in gateway-key qbank-key data-trusted ai-trusted anthropic; do
  [ -n "$(secret_arn "$s")" ] || missing_secrets+=("$(secret_name "$s")")
done
if [ ${#missing_secrets[@]} -gt 0 ]; then
  info "Missing or pending deletion: ${missing_secrets[*]}"
  $PREFLIGHT && die $EXIT_CONFIG "Secrets are missing (up.sh will create the service keys; the Anthropic key must be entered by you)."
  if [ ! -f "$ROOT/.secrets/gateway.env" ]; then
    node "$ROOT/scripts/gen-service-keys.mjs"
  fi
  "$AWS_DIR/create-secrets.sh" </dev/null || {
    rc=$?
    [ $rc -eq 4 ] && die $EXIT_NEED_SECRET "Run 'deploy/aws/create-secrets.sh' in a terminal and paste the Anthropic API key at the hidden prompt, then re-run up.sh."
    exit $rc
  }
fi
GW_ARN="$(secret_arn gateway-key)"; QB_ARN="$(secret_arn qbank-key)"
DT_ARN="$(secret_arn data-trusted)"; AT_ARN="$(secret_arn ai-trusted)"; AN_ARN="$(secret_arn anthropic)"
ok "All 5 secrets present under $SECRET_PREFIX/"

if $PREFLIGHT; then
  phase "Preflight passed"
  exit $EXIT_OK
fi

# ---------------------------------------------------------------------------
phase "Images (latest main of each service)"
for svc in "${SERVICES[@]}"; do   # sets IMG_db, IMG_data, ... (macOS bash 3.2 has no associative arrays)
  sha="$(main_sha "$svc")" || die $EXIT_FAILED "Can't read the latest commit of $GITHUB_OWNER/owlmate-$svc."
  printf -v "IMG_$svc" '%s' "ghcr.io/$GITHUB_OWNER/owlmate-$svc:$sha"
  info "$svc → ${sha:0:12}"
done

# ---------------------------------------------------------------------------
phase "CloudFormation stack '$STACK'"
BEFORE="$(stack_status)"
case "$BEFORE" in
  ROLLBACK_COMPLETE|CREATE_FAILED)
    die $EXIT_FAILED "Stack is $BEFORE from a failed first create; it must be deleted first (deploy/aws/down.sh)." ;;
  *_IN_PROGRESS) die $EXIT_FAILED "Stack is $BEFORE. Wait for it to finish, then re-run." ;;
esac
if [ "$BEFORE" = NONE ]; then
  # Newest Postgres 17.x that RDS offers here. Kept as-is on later updates (no surprise upgrades).
  PG_VERSION="$(aws rds describe-db-engine-versions --engine postgres \
    --query "DBEngineVersions[?starts_with(EngineVersion,'17.')].EngineVersion" --output text \
    | tr '\t' '\n' | grep -E '^17\.[0-9]+$' | sort -t. -k2,2n | tail -1)"
  [ -n "$PG_VERSION" ] || die $EXIT_FAILED "RDS offers no Postgres 17 in $AWS_REGION."
  PG_PARAM="DbEngineVersion=$PG_VERSION"
  info "Postgres $PG_VERSION"
else
  PG_PARAM="DbEngineVersion=$(aws cloudformation describe-stacks --stack-name "$STACK" \
    --query "Stacks[0].Parameters[?ParameterKey=='DbEngineVersion'].ParameterValue" --output text)"
fi
PARAMS=(
  "$PG_PARAM"
  "SupabaseUrl=$SUPABASE_URL" "SupabaseJwksUrl=$JWKS_URL" "SupabaseAnonKey=$SUPABASE_ANON_KEY"
  "WebImage=$IMG_web" "GatewayImage=$IMG_gateway" "DataImage=$IMG_data" "AiImage=$IMG_ai"
  "DbImage=$IMG_db" "QbankImage=$IMG_qbank"
  "GatewayKeySecretArn=$GW_ARN" "QbankKeySecretArn=$QB_ARN" "DataTrustedKeysSecretArn=$DT_ARN"
  "AiTrustedKeysSecretArn=$AT_ARN" "AnthropicApiKeySecretArn=$AN_ARN"
)
[ -n "${WEB_COUNT:-}" ] && PARAMS+=("WebCount=$WEB_COUNT")
[ -n "${GATEWAY_COUNT:-}" ] && PARAMS+=("GatewayCount=$GATEWAY_COUNT")
[ -n "${DATA_COUNT:-}" ] && PARAMS+=("DataCount=$DATA_COUNT")
[ -n "${AI_COUNT:-}" ] && PARAMS+=("AiCount=$AI_COUNT")
[ -n "${MAX_TASKS_PER_SERVICE:-}" ] && PARAMS+=("MaxTasksPerService=$MAX_TASKS_PER_SERVICE")
[ -n "${DB_INSTANCE_CLASS:-}" ] && PARAMS+=("DbInstanceClass=$DB_INSTANCE_CLASS")
[ -n "${DB_MULTI_AZ:-}" ] && PARAMS+=("DbMultiAz=$DB_MULTI_AZ")

if [ "$BEFORE" = NONE ]; then
  info "Creating the stack: about 20–30 minutes (most of it is the database)."
else
  info "Updating the stack (status was $BEFORE)."
fi
aws cloudformation deploy --stack-name "$STACK" \
  --template-file "$AWS_DIR/owlmate-stack.yaml" \
  --capabilities CAPABILITY_IAM \
  --no-fail-on-empty-changeset \
  --tags app=owlmate stack="$STACK" \
  --parameter-overrides "${PARAMS[@]}" \
  || { aws cloudformation describe-stack-events --stack-name "$STACK" --max-items 40 \
         --query "StackEvents[?contains(ResourceStatus,'FAILED')].[LogicalResourceId,ResourceStatusReason]" --output text >&2 || true
       die $EXIT_FAILED "Stack deploy failed (reasons above)."; }
ok "Stack is $(stack_status)"

# ---------------------------------------------------------------------------
if ! $SKIP_JOBS; then
  phase "Database migrations"
  "$AWS_DIR/run-job.sh" migrate
  phase "Question bank sync"
  "$AWS_DIR/run-job.sh" qbank-sync
fi

# ---------------------------------------------------------------------------
phase "Verify"
APP_URL="$(stack_output AppUrl)"
fails=0
check() {   # name, path, [tries]: new tasks take a minute or two to pass health checks
  local i tries="${3:-1}"
  for i in $(seq 1 "$tries"); do
    if curl -fsS --max-time 15 -o /dev/null "$APP_URL$2"; then ok "$1"; return 0; fi
    if [ "$i" -lt "$tries" ]; then sleep 20; fi
  done
  warn "$1 failed ($APP_URL$2)"; fails=$((fails+1))
}
check "web app answers" / 10
check "API answers (gateway → data → Postgres)" '/v1/questions?limit=1' 3

phase "Done"
info "App:   $APP_URL"
info "API:   $APP_URL/v1"
info "Supabase (once per new address): Authentication → URL Configuration →"
info "  Site URL: $APP_URL   Redirect URLs: add $APP_URL/**"
warn "Plain HTTP: sign-in links and tokens are not encrypted. Add a domain + HTTPS before sharing the app."
[ $fails -eq 0 ] || die $EXIT_FAILED "$fails check(s) failed. See deploy/aws/status.sh and the logs in CloudWatch (/$STACK/*)."
