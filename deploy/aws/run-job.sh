#!/usr/bin/env bash
# Runs a one-off OwlMate job on ECS Fargate and waits for it to finish.
#
#   deploy/aws/run-job.sh migrate        # apply database migrations (owlmate-db)
#   deploy/aws/run-job.sh qbank-sync     # load the question bank into the database (owlmate-qbank)
#
# STACK defaults to "owlmate". Exits non-zero if the job fails, and prints its logs.
set -euo pipefail

STACK="${STACK:-owlmate}"
JOB="${1:-}"
case "$JOB" in
  migrate) OUTPUT=MigrateTaskDefinition; PREFIX=db-migrate ;;
  qbank-sync) OUTPUT=QbankSyncTaskDefinition; PREFIX=qbank-sync ;;
  *) echo "usage: $0 migrate|qbank-sync" >&2; exit 2 ;;
esac

out() { aws cloudformation describe-stacks --stack-name "$STACK" --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }

CLUSTER="$(out ClusterName)"
TASK_DEF="$(out "$OUTPUT")"
SUBNETS="$(out PrivateSubnets)"
SG="$(out JobsSecurityGroup)"

echo "Starting $JOB on cluster $CLUSTER..."
TASK_ARN="$(aws ecs run-task \
  --cluster "$CLUSTER" \
  --launch-type FARGATE \
  --task-definition "$TASK_DEF" \
  --network-configuration "awsvpcConfiguration={subnets=[$SUBNETS],securityGroups=[$SG],assignPublicIp=DISABLED}" \
  --query 'tasks[0].taskArn' --output text)"

echo "Task $TASK_ARN running; waiting for it to stop..."
aws ecs wait tasks-stopped --cluster "$CLUSTER" --tasks "$TASK_ARN"

EXIT_CODE="$(aws ecs describe-tasks --cluster "$CLUSTER" --tasks "$TASK_ARN" --query 'tasks[0].containers[0].exitCode' --output text)"
REASON="$(aws ecs describe-tasks --cluster "$CLUSTER" --tasks "$TASK_ARN" --query 'tasks[0].stoppedReason' --output text)"

echo "--- logs ---"
aws logs tail "/$STACK/jobs" --log-stream-name-prefix "$PREFIX/" --since 30m || true
echo "------------"

if [ "$EXIT_CODE" = "0" ]; then
  echo "✓ $JOB succeeded"
else
  echo "✗ $JOB failed (exit code: $EXIT_CODE, reason: $REASON)" >&2
  exit 1
fi
