#!/usr/bin/env bash
# Shows what's running for OwlMate in AWS: stack state, ECS services, database, URLs. Read-only.
#
#   deploy/aws/status.sh
set -euo pipefail
. "$(dirname "$0")/lib.sh"

require_tools aws
load_config
require_aws_identity

phase "Stack '$STACK' in $AWS_REGION"
STATUS="$(stack_status)"
info "Status: $STATUS"
if [ "$STATUS" = NONE ]; then
  info "Nothing deployed. Leftovers from earlier deploys, if any:"
  aws rds describe-db-snapshots --snapshot-type manual \
    --query "DBSnapshots[?contains(DBSnapshotIdentifier,'$STACK')].[DBSnapshotIdentifier,SnapshotCreateTime,AllocatedStorage]" --output text \
    | sed 's/^/    snapshot  /' || true
  for s in gateway-key qbank-key data-trusted ai-trusted anthropic; do
    if [ -n "$(secret_arn "$s")" ]; then echo "    secret    $(secret_name "$s")"; fi
  done
  exit 0
fi
aws cloudformation describe-stacks --stack-name "$STACK" \
  --query 'Stacks[0].[LastUpdatedTime || CreationTime]' --output text | sed 's/^/  • Last change: /'

CLUSTER="$(stack_output ClusterName)"
if [ -n "$CLUSTER" ] && [ "$CLUSTER" != None ]; then
  phase "ECS services (cluster $CLUSTER)"
  aws ecs describe-services --cluster "$CLUSTER" --services web gateway data ai \
    --query 'services[].[serviceName,status,runningCount,desiredCount,deployments[0].rolloutState,taskDefinition]' \
    --output text | while read -r name st run want rollout td; do
      img="$(aws ecs describe-task-definition --task-definition "$td" --query 'taskDefinition.containerDefinitions[0].image' --output text)"
      printf '  %-8s %-7s %s/%s running  rollout=%-11s %s\n' "$name" "$st" "$run" "$want" "$rollout" "${img##*/}"
    done
fi

phase "Database"
aws rds describe-db-instances \
  --query "DBInstances[?TagList[?Key=='aws:cloudformation:stack-name' && Value=='$STACK']].[DBInstanceIdentifier,DBInstanceStatus,DBInstanceClass,EngineVersion,MultiAZ,DeletionProtection]" \
  --output text | while read -r id st cls ver maz dp; do
    printf '  %s  %s  %s  postgres %s  multi-az=%s  deletion-protection=%s\n' "$id" "$st" "$cls" "$ver" "$maz" "$dp"
  done

phase "Endpoints"
APP_URL="$(stack_output AppUrl)"
info "App: $APP_URL"
info "API: $APP_URL/v1"
code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 10 "$APP_URL/v1/questions?limit=1" || true)"
info "API /v1/questions → HTTP $code"

