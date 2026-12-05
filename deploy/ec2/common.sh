# Helpers for the test-server scripts in deploy/ec2/. Source it; don't run it.
# shellcheck shell=bash
EC2_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export OWLMATE_AWS_CONFIG="${OWLMATE_AWS_CONFIG:-$EC2_DIR/config.env}"
# Generic helpers (output, config loading, stack lookups) shared with the production scripts.
# shellcheck source=../aws/lib.sh
. "$EC2_DIR/../aws/lib.sh"

param_name() { echo "/$STACK/$1"; }

param_exists() {
  aws ssm get-parameter --name "$(param_name "$1")" --query Parameter.Name --output text >/dev/null 2>&1
}

# Waits until the server's Systems Manager agent is online (first boot takes a few minutes).
wait_for_agent() {
  local iid="$1" i st
  for i in $(seq 1 60); do
    st="$(aws ssm describe-instance-information --filters "Key=InstanceIds,Values=$iid" \
      --query 'InstanceInformationList[0].PingStatus' --output text 2>/dev/null || true)"
    [ "$st" = Online ] && { ok "Server is reachable through Systems Manager"; return 0; }
    [ "$i" = 1 ] && info "Waiting for the server to finish booting..."
    sleep 10
  done
  die $EXIT_FAILED "The server never came online in Systems Manager. Check the instance in the EC2 console."
}

# remote <instance-id> <timeout-seconds> <script-text>: runs a bash script on the server as root
# through Systems Manager (no SSH), waits, prints its output, and returns its exit status.
# Never put secrets in the script: Systems Manager keeps the command text in its history.
remote() {
  local iid="$1" timeout="$2" script="$3" tmp cmd_id st i
  tmp="$(mktemp)"
  node -e 'const [s,t]=process.argv.slice(1);console.log(JSON.stringify({commands:[s],executionTimeout:[t]}))' \
    "$script" "$timeout" > "$tmp"
  cmd_id="$(aws ssm send-command --instance-ids "$iid" --document-name AWS-RunShellScript \
    --comment "owlmate $STACK" --timeout-seconds 600 --parameters "file://$tmp" \
    --query Command.CommandId --output text)"
  rm -f "$tmp"
  for i in $(seq 1 $(( timeout / 5 + 24 ))); do
    st="$(aws ssm get-command-invocation --command-id "$cmd_id" --instance-id "$iid" \
      --query Status --output text 2>/dev/null || echo Pending)"
    case "$st" in Pending|InProgress|Delayed) sleep 5 ;; *) break ;; esac
  done
  aws ssm get-command-invocation --command-id "$cmd_id" --instance-id "$iid" \
    --query StandardOutputContent --output text | sed 's/^/    /'
  if [ "$st" != Success ]; then
    aws ssm get-command-invocation --command-id "$cmd_id" --instance-id "$iid" \
      --query StandardErrorContent --output text | tail -30 | sed 's/^/    /' >&2
    warn "Command on the server ended with status $st"
    return 1
  fi
}
