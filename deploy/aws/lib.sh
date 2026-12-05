# Shared helpers for deploy/aws/*.sh. Source it; don't run it.
# shellcheck shell=bash disable=SC2034

# Exit codes the scripts (and the owlmate-aws skill) rely on.
EXIT_OK=0
EXIT_FAILED=1
EXIT_CONFIG=2        # missing tool, credentials or configuration
EXIT_NEED_SECRET=4   # a secret (Anthropic API key) must be entered by a person

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
AWS_DIR="$ROOT/deploy/aws"
# Each deployment (deploy/aws = production cluster, deploy/ec2 = test server) has its own config.env.
CONFIG_FILE="${OWLMATE_AWS_CONFIG:-$AWS_DIR/config.env}"
SERVICES=(db data ai gateway qbank web)

phase() { printf '\n\033[1m▶ %s\033[0m\n' "$*"; }
ok()    { printf '  ✓ %s\n' "$*"; }
info()  { printf '  • %s\n' "$*"; }
warn()  { printf '  ! %s\n' "$*" >&2; }
die()   { local code="$1"; shift; printf '  ✗ %s\n' "$*" >&2; exit "$code"; }

load_config() {
  [ -f "$CONFIG_FILE" ] || die $EXIT_CONFIG "No config at $CONFIG_FILE. Copy config.example.env next to it to config.env and fill it in."
  set -a
  # shellcheck disable=SC1090
  . "$CONFIG_FILE"
  set +a
  STACK="${STACK:-owlmate}"
  GITHUB_OWNER="${GITHUB_OWNER:-divyajain987}"
  SECRET_PREFIX="${SECRET_PREFIX:-$STACK}"
  : "${AWS_REGION:?AWS_REGION must be set in $CONFIG_FILE}"
  export AWS_REGION AWS_DEFAULT_REGION="$AWS_REGION" STACK GITHUB_OWNER SECRET_PREFIX
}

require_config() {
  local missing=()
  for v in "$@"; do [ -n "${!v:-}" ] || missing+=("$v"); done
  [ ${#missing[@]} -eq 0 ] || die $EXIT_CONFIG "Set these in $CONFIG_FILE: ${missing[*]}"
}

require_tools() {
  for t in "$@"; do command -v "$t" >/dev/null || die $EXIT_CONFIG "'$t' is not installed."; done
}

require_aws_identity() {
  local who
  who="$(aws sts get-caller-identity --query Arn --output text 2>/dev/null)" \
    || die $EXIT_CONFIG "AWS CLI has no working credentials. Run 'aws configure sso' (or 'aws configure') yourself, then retry."
  ACCOUNT_ID="$(aws sts get-caller-identity --query Account --output text)"
  ok "AWS: $who (account $ACCOUNT_ID, region $AWS_REGION)"
}

stack_status() {
  aws cloudformation describe-stacks --stack-name "$STACK" --query 'Stacks[0].StackStatus' --output text 2>/dev/null || echo NONE
}

stack_output() {
  aws cloudformation describe-stacks --stack-name "$STACK" \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text
}

secret_name() {
  case "$1" in
    gateway-key) echo "$SECRET_PREFIX/gateway/service-private-key" ;;
    qbank-key) echo "$SECRET_PREFIX/qbank/service-private-key" ;;
    data-trusted) echo "$SECRET_PREFIX/data/trusted-service-keys" ;;
    ai-trusted) echo "$SECRET_PREFIX/ai/trusted-service-keys" ;;
    anthropic) echo "$SECRET_PREFIX/ai/anthropic-api-key" ;;
  esac
}

# ARN of a usable secret; empty if it doesn't exist or is pending deletion.
secret_arn() {
  local out
  out="$(aws secretsmanager describe-secret --secret-id "$(secret_name "$1")" --query '[ARN, DeletedDate]' --output text 2>/dev/null)" || return 0
  case "$out" in *None) echo "${out%%[[:space:]]*}" ;; esac
}

main_sha() { gh api "repos/$GITHUB_OWNER/owlmate-$1/commits/main" -q .sha; }

# Prints the calling script's header comment (its usage text).
usage() { awk 'NR > 1 { if (/^#/) { sub(/^# ?/, ""); print } else exit }' "$0"; }
