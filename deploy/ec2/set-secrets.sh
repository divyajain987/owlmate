#!/usr/bin/env bash
# Stores the test server's secrets in AWS Systems Manager Parameter Store (SecureString, free tier):
#   /<STACK>/env/{gateway,data,ai,qbank}   the service key files from .secrets/
#   /<STACK>/anthropic-api-key             the Anthropic API key
#
#   deploy/ec2/set-secrets.sh
#
# The Anthropic key comes from $ANTHROPIC_API_KEY if set, otherwise from a hidden prompt.
# Press Enter at the prompt to keep the stored one. Values never appear on a command line.
# Exits 4 if no Anthropic key is stored and none was given (run it in a terminal).
set -euo pipefail
. "$(dirname "$0")/common.sh"

load_config
require_tools aws node
require_aws_identity

if [ ! -f "$ROOT/.secrets/gateway.env" ]; then
  info "No service keys yet; generating them in .secrets/"
  node "$ROOT/scripts/gen-service-keys.mjs"
fi

put() {   # name, file
  aws ssm put-parameter --name "$(param_name "$1")" --type SecureString --overwrite \
    --value "file://$2" >/dev/null
  ok "Stored $(param_name "$1")"
}

for svc in gateway data ai qbank; do
  put "env/$svc" "$ROOT/.secrets/$svc.env"
done

KEY="${ANTHROPIC_API_KEY:-}"
if [ -z "$KEY" ] && [ -t 0 ]; then
  read -rsp "  Anthropic API key (input hidden; Enter to keep the stored one): " KEY; echo
fi
if [ -n "$KEY" ]; then
  tmp="$(mktemp)"; chmod 600 "$tmp"; printf '%s' "$KEY" > "$tmp"
  put anthropic-api-key "$tmp"
  rm -f "$tmp"
elif param_exists anthropic-api-key; then
  ok "Keeping the stored Anthropic API key"
else
  die $EXIT_NEED_SECRET "No Anthropic API key stored. Run deploy/ec2/set-secrets.sh in a terminal to enter it."
fi
unset KEY ANTHROPIC_API_KEY
