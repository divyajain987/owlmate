#!/usr/bin/env bash
# Stores OwlMate's service keys and the Anthropic API key in AWS Secrets Manager,
# then writes the secret ARNs to .secrets/aws-secret-arns.env for the stack deploy.
#
# Prerequisites: `node scripts/gen-service-keys.mjs` has been run, and the AWS CLI
# is configured for the target account and region. Safe to re-run: existing secrets
# get a new version instead of being duplicated.
#
# The Anthropic key comes from $ANTHROPIC_API_KEY if set, otherwise from a hidden prompt.
# If neither is given and the secret already exists, the stored key is kept.
set -euo pipefail

PREFIX="${PREFIX:-${SECRET_PREFIX:-owlmate}}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
DIR="$ROOT/.secrets"
[ -f "$DIR/gateway.env" ] || { echo "No .secrets/ found. Run: node scripts/gen-service-keys.mjs" >&2; exit 1; }

# Value of KEY in .secrets/<service>.env, without surrounding single quotes.
val() { sed -n "s/^$2=//p" "$DIR/$1.env" | sed "s/^'//; s/'\$//"; }

# Create or update a secret, passing the value through a private temp file (never on the command line).
put() {
  local name="$1" value="$2" tmp arn
  tmp="$(mktemp)"; chmod 600 "$tmp"; printf '%s' "$value" > "$tmp"
  if arn="$(aws secretsmanager describe-secret --secret-id "$name" --query ARN --output text 2>/dev/null)"; then
    aws secretsmanager put-secret-value --secret-id "$name" --secret-string "file://$tmp" >/dev/null
  else
    arn="$(aws secretsmanager create-secret --name "$name" --secret-string "file://$tmp" --query ARN --output text)"
  fi
  rm -f "$tmp"
  echo "$arn"
}

# A secret deleted by an earlier teardown (down.sh --delete-secrets) stays "pending deletion" for
# 7 days and blocks creating one with the same name, so bring those back first.
for name in gateway/service-private-key qbank/service-private-key data/trusted-service-keys \
            ai/trusted-service-keys ai/anthropic-api-key; do
  deleted="$(aws secretsmanager describe-secret --secret-id "$PREFIX/$name" --query DeletedDate --output text 2>/dev/null || echo None)"
  if [ "$deleted" != None ]; then
    aws secretsmanager restore-secret --secret-id "$PREFIX/$name" >/dev/null
    echo "Restored $PREFIX/$name (was pending deletion)"
  fi
done

ANTHROPIC_KEY="${ANTHROPIC_API_KEY:-}"
if [ -z "$ANTHROPIC_KEY" ] && [ -t 0 ]; then
  read -rsp "Anthropic API key (input hidden; Enter to keep the stored one): " ANTHROPIC_KEY; echo
fi
EXISTING_ANTHROPIC_ARN="$(aws secretsmanager describe-secret --secret-id "$PREFIX/ai/anthropic-api-key" --query ARN --output text 2>/dev/null || true)"
if [ -z "$ANTHROPIC_KEY" ] && [ -z "$EXISTING_ANTHROPIC_ARN" ]; then
  echo "An Anthropic API key is required for owlmate-ai. Run this script in a terminal to enter it." >&2
  exit 4
fi

echo "Writing secrets under $PREFIX/ in ${AWS_REGION:-$(aws configure get region || echo 'your default region')}..."
GATEWAY_KEY_ARN="$(put "$PREFIX/gateway/service-private-key" "$(val gateway SERVICE_PRIVATE_KEY_B64)")"
QBANK_KEY_ARN="$(put "$PREFIX/qbank/service-private-key" "$(val qbank SERVICE_PRIVATE_KEY_B64)")"
DATA_TRUSTED_ARN="$(put "$PREFIX/data/trusted-service-keys" "$(val data TRUSTED_SERVICE_KEYS)")"
AI_TRUSTED_ARN="$(put "$PREFIX/ai/trusted-service-keys" "$(val ai TRUSTED_SERVICE_KEYS)")"
if [ -n "$ANTHROPIC_KEY" ]; then
  ANTHROPIC_ARN="$(put "$PREFIX/ai/anthropic-api-key" "$ANTHROPIC_KEY")"
else
  ANTHROPIC_ARN="$EXISTING_ANTHROPIC_ARN"
  echo "Keeping the stored Anthropic API key."
fi
unset ANTHROPIC_KEY ANTHROPIC_API_KEY

cat > "$DIR/aws-secret-arns.env" <<EOF
GatewayKeySecretArn=$GATEWAY_KEY_ARN
QbankKeySecretArn=$QBANK_KEY_ARN
DataTrustedKeysSecretArn=$DATA_TRUSTED_ARN
AiTrustedKeysSecretArn=$AI_TRUSTED_ARN
AnthropicApiKeySecretArn=$ANTHROPIC_ARN
EOF
chmod 600 "$DIR/aws-secret-arns.env"
echo "✓ 5 secrets stored. ARNs written to .secrets/aws-secret-arns.env"
