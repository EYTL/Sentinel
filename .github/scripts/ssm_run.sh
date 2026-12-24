#!/usr/bin/env bash
# ssm_run.sh: run shell commands on an instance with SSM Run Command, wait, print the output,
# and exit non-zero if the commands failed. Used by deploy.yml.
#
#   usage: ssm_run.sh <instance-id> <parameters.json> <comment>
#   parameters.json: {"commands": ["...", "..."]} for the AWS-RunShellScript document
set -euo pipefail

INSTANCE_ID=$1
PARAMS=$2
COMMENT=$3

command_id=$(aws ssm send-command \
  --instance-ids "$INSTANCE_ID" \
  --document-name AWS-RunShellScript \
  --comment "${COMMENT:0:100}" \
  --timeout-seconds 600 \
  --parameters "file://$PARAMS" \
  --query Command.CommandId --output text)
echo "SSM command $command_id sent to $INSTANCE_ID"

# Poll every 5 seconds for up to 10 minutes. (The CLI's built-in waiter gives up after 100 s,
# which is shorter than a first image pull.)
status=Pending
for _ in $(seq 120); do
  sleep 5
  status=$(aws ssm get-command-invocation --command-id "$command_id" --instance-id "$INSTANCE_ID" \
    --query Status --output text 2>/dev/null || echo Pending)
  case "$status" in
    Pending|InProgress|Delayed) continue ;;
    *) break ;;
  esac
done

echo "----- output from the instance -----"
aws ssm get-command-invocation --command-id "$command_id" --instance-id "$INSTANCE_ID" \
  --query StandardOutputContent --output text || true
echo "----- errors from the instance -----"
aws ssm get-command-invocation --command-id "$command_id" --instance-id "$INSTANCE_ID" \
  --query StandardErrorContent --output text || true

echo "Status: $status"
[ "$status" = Success ]
