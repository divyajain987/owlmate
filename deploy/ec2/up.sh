#!/usr/bin/env bash
# Deploys (or updates) the OwlMate TEST SERVER: one small EC2 server running the whole stack with
# Docker Compose, over plain HTTP at the server's public IP. Safe to re-run.
#
#   deploy/ec2/up.sh               # create the server if needed, deploy the latest main of every service
#   deploy/ec2/up.sh --preflight   # check tools, AWS sign-in, config, Supabase keys, secrets; change nothing
#   deploy/ec2/up.sh --skip-jobs   # don't run migrations and the question bank sync
#
# Settings: deploy/ec2/config.env (see config.example.env). Production uses deploy/aws/ instead.
# Exit codes: 0 ok, 1 failed, 2 setup missing,
# 4 Anthropic API key must be entered by a person (run deploy/ec2/set-secrets.sh in a terminal).
set -euo pipefail
. "$(dirname "$0")/common.sh"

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
require_tools aws gh node curl tar base64
load_config
require_config SUPABASE_URL SUPABASE_ANON_KEY
case "$SUPABASE_URL" in
  *your-project-ref*) die $EXIT_CONFIG "config.env still has the placeholder SUPABASE_URL. Edit $CONFIG_FILE." ;;
  https://*) ;;
  *) die $EXIT_CONFIG "SUPABASE_URL should look like https://<project-ref>.supabase.co" ;;
esac
gh auth status >/dev/null 2>&1 || die $EXIT_CONFIG "GitHub CLI is not signed in. Run 'gh auth login' yourself."
ok "GitHub CLI signed in"
require_aws_identity
if curl -fsS --max-time 10 "$SUPABASE_URL/auth/v1/.well-known/jwks.json" | grep -q '"kid"'; then
  ok "Supabase signing keys published"
else
  die $EXIT_CONFIG "No signing keys at $SUPABASE_URL/auth/v1/.well-known/jwks.json. In Supabase: Project Settings → JWT Keys → switch to asymmetric (ECC) signing keys."
fi
ok "Stack '$STACK' (status: $(stack_status))"

# ---------------------------------------------------------------------------
phase "Secrets (Parameter Store /$STACK/)"
missing=()
for p in env/gateway env/data env/ai env/qbank anthropic-api-key; do
  param_exists "$p" || missing+=("$(param_name "$p")")
done
if [ ${#missing[@]} -gt 0 ]; then
  info "Missing: ${missing[*]}"
  $PREFLIGHT && die $EXIT_CONFIG "Secrets are missing (up.sh stores the service keys; the Anthropic key must be entered by you)."
  "$EC2_DIR/set-secrets.sh" </dev/null || {
    rc=$?
    [ $rc -eq 4 ] && die $EXIT_NEED_SECRET "Run 'deploy/ec2/set-secrets.sh' in a terminal and paste the Anthropic API key at the hidden prompt, then re-run up.sh."
    exit $rc
  }
fi
ok "All 5 secrets present"

if $PREFLIGHT; then
  phase "Preflight passed"
  exit $EXIT_OK
fi

# ---------------------------------------------------------------------------
phase "Server (CloudFormation stack '$STACK')"
BEFORE="$(stack_status)"
case "$BEFORE" in
  ROLLBACK_COMPLETE|CREATE_FAILED)
    die $EXIT_FAILED "Stack is $BEFORE from a failed first create; it must be deleted first (deploy/ec2/down.sh)." ;;
  *_IN_PROGRESS) die $EXIT_FAILED "Stack is $BEFORE. Wait for it to finish, then re-run." ;;
esac
if [ "$BEFORE" = NONE ]; then
  # Latest Amazon Linux 2023 at create time; kept after that, since a new image replaces the server.
  AMI="$(aws ssm get-parameter --name /aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64 \
    --query Parameter.Value --output text)"
  info "Creating the server ($AMI, ${INSTANCE_TYPE:-t3.small}): about 3–5 minutes."
else
  AMI="$(aws cloudformation describe-stacks --stack-name "$STACK" \
    --query "Stacks[0].Parameters[?ParameterKey=='ImageId'].ParameterValue" --output text)"
fi
aws cloudformation deploy --stack-name "$STACK" \
  --template-file "$EC2_DIR/owlmate-server.yaml" \
  --capabilities CAPABILITY_IAM \
  --no-fail-on-empty-changeset \
  --tags app=owlmate stack="$STACK" purpose=test \
  --parameter-overrides "ImageId=$AMI" "InstanceType=${INSTANCE_TYPE:-t3.small}" \
  || { aws cloudformation describe-stack-events --stack-name "$STACK" --max-items 30 \
         --query "StackEvents[?contains(ResourceStatus,'FAILED')].[LogicalResourceId,ResourceStatusReason]" --output text >&2 || true
       die $EXIT_FAILED "Server stack failed (reasons above)."; }
IID="$(stack_output InstanceId)"
IP="$(stack_output PublicIp)"
ok "Server $IID at $IP"
wait_for_agent "$IID"

# ---------------------------------------------------------------------------
phase "Images (latest main of each service)"
for svc in "${SERVICES[@]}"; do   # sets IMG_db, IMG_data, ... (macOS bash 3.2 has no associative arrays)
  sha="$(main_sha "$svc")" || die $EXIT_FAILED "Can't read the latest commit of $GITHUB_OWNER/owlmate-$svc."
  printf -v "IMG_$svc" '%s' "ghcr.io/$GITHUB_OWNER/owlmate-$svc:$sha"
  info "$svc → ${sha:0:12}"
done

# ---------------------------------------------------------------------------
phase "Deploying on the server"
if [ -n "${DOMAIN:-}" ]; then SITE_ADDRESS="$DOMAIN"; APP_URL="https://$DOMAIN"; else SITE_ADDRESS=":80"; APP_URL="http://$IP"; fi
BUNDLE="$(COPYFILE_DISABLE=1 tar -czf - -C "$EC2_DIR/server" compose.yaml Caddyfile deploy.sh | base64 | tr -d '\n')"
# shellcheck disable=SC2154  # IMG_* are set with printf -v above
SCRIPT="set -euo pipefail
mkdir -p /opt/owlmate && cd /opt/owlmate
echo '$BUNDLE' | base64 -d | tar -xzf -
$(for kv in "STACK=$STACK" "AWS_REGION=$AWS_REGION" "SUPABASE_URL=$SUPABASE_URL" "SUPABASE_ANON_KEY=$SUPABASE_ANON_KEY" \
            "APP_ORIGIN=$APP_URL" "SITE_ADDRESS=$SITE_ADDRESS" "SKIP_JOBS=$SKIP_JOBS" \
            "WEB_IMAGE=$IMG_web" "GATEWAY_IMAGE=$IMG_gateway" "DATA_IMAGE=$IMG_data" "AI_IMAGE=$IMG_ai" \
            "DB_IMAGE=$IMG_db" "QBANK_IMAGE=$IMG_qbank"; do printf 'export %s=%q\n' "${kv%%=*}" "${kv#*=}"; done)
bash deploy.sh"
remote "$IID" 1500 "$SCRIPT" || die $EXIT_FAILED "Deploy on the server failed (output above). More: deploy/ec2/status.sh --logs"

# ---------------------------------------------------------------------------
phase "Verify"
fails=0
check() {   # name, path, tries
  local i
  for i in $(seq 1 "$3"); do
    if curl -fsS --max-time 15 -o /dev/null "$APP_URL$2"; then ok "$1"; return 0; fi
    if [ "$i" -lt "$3" ]; then sleep 10; fi
  done
  warn "$1 failed ($APP_URL$2)"; fails=$((fails+1))
}
check "web app answers" / 12
check "API answers (gateway → data → Postgres)" '/v1/questions?limit=1' 3

phase "Done"
info "App:   $APP_URL"
info "API:   $APP_URL/v1"
info "Supabase (once per new address): Authentication → URL Configuration →"
info "  Site URL: $APP_URL   Redirect URLs: add $APP_URL/**"
[ -n "${DOMAIN:-}" ] || warn "Plain HTTP: sign-in links and tokens are not encrypted. Set DOMAIN in config.env for HTTPS."
[ $fails -eq 0 ] || die $EXIT_FAILED "$fails check(s) failed. See deploy/ec2/status.sh --logs"
