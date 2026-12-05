#!/usr/bin/env bash
# Tears down the OwlMate stack in AWS. Destructive: every running service, the load balancer, the
# network and the database instance are deleted. A final database snapshot is always kept
# (the stack's DeletionPolicy); delete it yourself when you no longer need the data.
#
#   deploy/aws/down.sh --confirm <stack-name> [--delete-secrets]
#
#   --confirm <stack>   required; must equal STACK from config.env (guards against the wrong stack)
#   --delete-secrets    also schedule the 5 secrets under $SECRET_PREFIX/ for deletion (7-day recovery window)
#
# Without --confirm it only prints what would be deleted.
set -euo pipefail
. "$(dirname "$0")/lib.sh"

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
DB_ID=""
if [ "$STATUS" != NONE ]; then
  DB_ID="$(aws cloudformation describe-stack-resource --stack-name "$STACK" --logical-resource-id Database \
    --query StackResourceDetail.PhysicalResourceId --output text 2>/dev/null || true)"
fi

phase "Teardown plan (account $ACCOUNT_ID, region $AWS_REGION)"
if [ "$STATUS" = NONE ]; then
  info "Stack '$STACK' does not exist."
else
  info "DELETE stack '$STACK' ($STATUS): ECS services, load balancer, VPC + NAT gateway, log groups, IAM roles"
  info "DELETE database ${DB_ID:-?}; a final snapshot is kept (storage is billed until you delete it)"
fi
$DEL_SECRETS && info "SCHEDULE DELETION of secrets under $SECRET_PREFIX/ (recoverable for 7 days)" \
             || info "KEEP secrets under $SECRET_PREFIX/ (about US\$0.40/secret/month)"

if [ "$CONFIRM" != "$STACK" ]; then
  [ -z "$CONFIRM" ] || warn "--confirm '$CONFIRM' does not match stack '$STACK'."
  printf '\n  Nothing deleted. To go ahead: deploy/aws/down.sh --confirm %s%s\n' "$STACK" \
    "$($DEL_SECRETS && echo ' --delete-secrets')"
  exit $EXIT_CONFIG
fi

if [ "$STATUS" != NONE ]; then
  case "$STATUS" in *_IN_PROGRESS) [ "$STATUS" = DELETE_IN_PROGRESS ] || die $EXIT_FAILED "Stack is $STATUS. Wait for it to finish, then re-run." ;; esac

  if [ -n "$DB_ID" ] && [ "$DB_ID" != None ] && aws rds describe-db-instances --db-instance-identifier "$DB_ID" >/dev/null 2>&1; then
    phase "Database $DB_ID"
    aws rds modify-db-instance --db-instance-identifier "$DB_ID" --no-deletion-protection --apply-immediately >/dev/null
    ok "Deletion protection off"
  fi

  phase "Stack '$STACK'"
  [ "$STATUS" = DELETE_IN_PROGRESS ] || aws cloudformation delete-stack --stack-name "$STACK"
  info "Deleting: this usually takes 10–20 minutes..."
  if ! aws cloudformation wait stack-delete-complete --stack-name "$STACK"; then
    aws cloudformation describe-stack-events --stack-name "$STACK" --max-items 40 \
      --query "StackEvents[?ResourceStatus=='DELETE_FAILED'].[LogicalResourceId,ResourceStatusReason]" --output text >&2 || true
    die $EXIT_FAILED "Stack delete failed (reasons above). Fix them and re-run down.sh."
  fi
  ok "Stack deleted"
fi

if $DEL_SECRETS; then
  phase "Secrets"
  for s in gateway-key qbank-key data-trusted ai-trusted anthropic; do
    n="$(secret_name "$s")"
    if [ -n "$(secret_arn "$s")" ]; then
      aws secretsmanager delete-secret --secret-id "$n" --recovery-window-in-days 7 >/dev/null
      ok "Scheduled $n for deletion"
    fi
  done
  rm -f "$ROOT/.secrets/aws-secret-arns.env"
fi

phase "Teardown complete"
info "Sign-in accounts live in Supabase and are untouched."
if [ -n "$DB_ID" ]; then
  aws rds describe-db-snapshots --db-instance-identifier "$DB_ID" --snapshot-type manual \
    --query 'DBSnapshots[].[DBSnapshotIdentifier,SnapshotCreateTime]' --output text 2>/dev/null | sed 's/^/  • kept snapshot: /' || true
  info "Delete a snapshot when you no longer need it: aws rds delete-db-snapshot --db-snapshot-identifier <id>"
fi
exit 0
