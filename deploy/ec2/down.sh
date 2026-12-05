#!/usr/bin/env bash
# Tears down the OwlMate TEST SERVER. Deletes the server, its public IP and its network.
# The Postgres data disk is snapshotted automatically before it's deleted (the stack's
# DeletionPolicy), so the data can be restored; delete the snapshot yourself when it's not needed.
#
#   deploy/ec2/down.sh --confirm <stack-name> [--delete-secrets]
#
#   --confirm <stack>   required; must equal STACK from deploy/ec2/config.env
#   --delete-secrets    also delete the parameters under /<stack>/ (service keys, Anthropic key)
#
# Without --confirm it only prints what would be deleted.
set -euo pipefail
. "$(dirname "$0")/common.sh"

CONFIRM=""; DEL_SECRETS=false
while [ $# -gt 0 ]; do
  case "$1" in
    --confirm) CONFIRM="${2:-}"; shift ;;
    --delete-secrets) DEL_SECRETS=true ;;
    -h|--help) usage; exit 0 ;;
    *) die $EXIT_CONFIG "Unknown option: $1" ;;
  esac
  shift
done

require_tools aws
load_config
require_aws_identity
STATUS="$(stack_status)"
VOL=""
[ "$STATUS" = NONE ] || VOL="$(stack_output DataVolumeId)"

phase "Teardown plan (account $ACCOUNT_ID, region $AWS_REGION)"
if [ "$STATUS" = NONE ]; then
  info "Test server stack '$STACK' does not exist."
else
  info "DELETE stack '$STACK' ($STATUS): the server, its public IP, its network and permissions"
  info "SNAPSHOT then DELETE the Postgres data disk $VOL (snapshot kept, a few cents a month)"
fi
if $DEL_SECRETS; then info "DELETE the secrets under /$STACK/ in Parameter Store"; else info "KEEP the secrets under /$STACK/ (free)"; fi
info "Sign-in accounts live in Supabase and are untouched."

if [ "$CONFIRM" != "$STACK" ]; then
  [ -z "$CONFIRM" ] || warn "--confirm '$CONFIRM' does not match stack '$STACK'."
  printf '\n  Nothing deleted. To go ahead: deploy/ec2/down.sh --confirm %s%s\n' "$STACK" "$($DEL_SECRETS && echo ' --delete-secrets')"
  exit $EXIT_CONFIG
fi

if [ "$STATUS" != NONE ]; then
  case "$STATUS" in *_IN_PROGRESS) [ "$STATUS" = DELETE_IN_PROGRESS ] || die $EXIT_FAILED "Stack is $STATUS. Wait for it to finish, then re-run." ;; esac
  phase "Stack '$STACK'"
  [ "$STATUS" = DELETE_IN_PROGRESS ] || aws cloudformation delete-stack --stack-name "$STACK"
  info "Deleting (the data disk snapshot comes first): usually 5–10 minutes..."
  if ! aws cloudformation wait stack-delete-complete --stack-name "$STACK"; then
    aws cloudformation describe-stack-events --stack-name "$STACK" --max-items 30 \
      --query "StackEvents[?ResourceStatus=='DELETE_FAILED'].[LogicalResourceId,ResourceStatusReason]" --output text >&2 || true
    die $EXIT_FAILED "Stack delete failed (reasons above). Fix them and re-run down.sh."
  fi
  ok "Stack deleted"
fi

if $DEL_SECRETS; then
  phase "Secrets"
  for p in env/gateway env/data env/ai env/qbank anthropic-api-key; do
    if param_exists "$p"; then aws ssm delete-parameter --name "$(param_name "$p")"; ok "Deleted $(param_name "$p")"; fi
  done
fi

phase "Teardown complete"
if [ -n "$VOL" ]; then
  # Label the snapshot CloudFormation took, so status.sh can find it later.
  for snap in $(aws ec2 describe-snapshots --owner-ids self --filters "Name=volume-id,Values=$VOL" \
                  --query 'Snapshots[].SnapshotId' --output text); do
    aws ec2 create-tags --resources "$snap" --tags "Key=Name,Value=$STACK-data" "Key=owlmate-stack,Value=$STACK" || true
  done
fi
aws ec2 describe-snapshots --owner-ids self --filters "Name=tag:owlmate-stack,Values=$STACK" \
  --query 'Snapshots[].[SnapshotId,StartTime]' --output text 2>/dev/null | sed 's/^/  • kept data snapshot: /' || true
info "Delete a snapshot when you no longer need the data: aws ec2 delete-snapshot --snapshot-id <id>"
exit 0
