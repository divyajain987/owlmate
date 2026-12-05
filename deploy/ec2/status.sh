#!/usr/bin/env bash
# Shows the OwlMate test server: stack, server state, containers, address, API health. Read-only.
#
#   deploy/ec2/status.sh          # summary
#   deploy/ec2/status.sh --logs   # also the last 40 log lines of every service
set -euo pipefail
. "$(dirname "$0")/common.sh"

LOGS=false
for a in "$@"; do
  case "$a" in
    --logs) LOGS=true ;;
    -h|--help) usage; exit 0 ;;
    *) die $EXIT_CONFIG "Unknown option: $a" ;;
  esac
done

require_tools aws node curl
load_config
require_aws_identity

phase "Test server stack '$STACK' in $AWS_REGION"
STATUS="$(stack_status)"
info "Status: $STATUS"
if [ "$STATUS" = NONE ]; then
  info "Nothing deployed. Leftovers from earlier test servers, if any:"
  aws ec2 describe-snapshots --owner-ids self --filters "Name=tag:owlmate-stack,Values=$STACK" \
    --query 'Snapshots[].[SnapshotId,StartTime,VolumeSize]' --output text | sed 's/^/    data snapshot  /' || true
  aws ssm get-parameters-by-path --path "/$STACK/" --recursive --query 'Parameters[].Name' --output text \
    | tr '\t' '\n' | sed '/^$/d; s/^/    secret         /' || true
  exit 0
fi

IID="$(stack_output InstanceId)"
APP_URL="${DOMAIN:+https://$DOMAIN}"; APP_URL="${APP_URL:-$(stack_output AppUrl)}"
aws ec2 describe-instances --instance-ids "$IID" \
  --query 'Reservations[0].Instances[0].[InstanceId,InstanceType,State.Name,LaunchTime]' --output text \
  | while read -r id type state since; do info "Server: $id  $type  $state  (since $since)"; done
info "App: $APP_URL"
code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "$APP_URL/v1/questions?limit=1" || true)"
info "API /v1/questions → HTTP $code"

phase "Containers"
script='cd /opt/owlmate 2>/dev/null || { echo "not deployed yet"; exit 0; }
docker compose --env-file app.env ps --format "table {{.Service}}\t{{.State}}\t{{.Status}}"
echo; free -m | head -2; df -h /var/lib/owlmate | tail -1'
if $LOGS; then
  script="$script
echo; docker compose --env-file app.env logs --no-color --tail 40 2>&1 | tail -300"
fi
remote "$IID" 120 "$script" || true
