#!/usr/bin/env bash
# Stores OwlMate's service keys and the Anthropic API key in AWS Secrets Manager,
# then writes the secret ARNs to .secrets/aws-secret-arns.env for the stack deploy.
#
# Prerequisites: `node scripts/gen-service-keys.mjs` has been run, and the AWS CLI
# is configured for the target account and region. Safe to re-run: existing secrets
# get a new version instead of being duplicated.
set -euo pipefail

PREFIX="${PREFIX:-owlmate}"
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

read -rsp "Anthropic API key (input hidden): " ANTHROPIC_KEY; echo
[ -n "$ANTHROPIC_KEY" ] || { echo "An Anthropic API key is required for owlmate-ai." >&2; exit 1; }

echo "Writing secrets under $PREFIX/ in $(aws configure get region || echo 'your default region')..."
GATEWAY_KEY_ARN="$(put "$PREFIX/gateway/service-private-key" "$(val gateway SERVICE_PRIVATE_KEY_B64)")"
QBANK_KEY_ARN="$(put "$PREFIX/qbank/service-private-key" "$(val qbank SERVICE_PRIVATE_KEY_B64)")"
DATA_TRUSTED_ARN="$(put "$PREFIX/data/trusted-service-keys" "$(val data TRUSTED_SERVICE_KEYS)")"
AI_TRUSTED_ARN="$(put "$PREFIX/ai/trusted-service-keys" "$(val ai TRUSTED_SERVICE_KEYS)")"
ANTHROPIC_ARN="$(put "$PREFIX/ai/anthropic-api-key" "$ANTHROPIC_KEY")"
unset ANTHROPIC_KEY

cat > "$DIR/aws-secret-arns.env" <<EOF
GatewayKeySecretArn=$GATEWAY_KEY_ARN
QbankKeySecretArn=$QBANK_KEY_ARN
DataTrustedKeysSecretArn=$DATA_TRUSTED_ARN
AiTrustedKeysSecretArn=$AI_TRUSTED_ARN
AnthropicApiKeySecretArn=$ANTHROPIC_ARN
EOF
echo "✓ 5 secrets stored. ARNs written to .secrets/aws-secret-arns.env"
