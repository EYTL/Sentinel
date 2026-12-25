#!/usr/bin/env bash
# deploy.sh: runs ON the EC2 instance (as root, through SSM Run Command or a Session Manager shell).
# Deploys one version of both images, checks it, and rolls back to the last good version if not.
#
#   usage: deploy.sh <image-tag> <ecr-registry> [region]
#   e.g.   deploy.sh 9e2f377... 123456789012.dkr.ecr.ap-south-1.amazonaws.com ap-south-1
#
# Steps:
#   1. remember the version that runs now (/opt/sentinel/current_sha)
#   2. log in to ECR, write .env with the new tag, docker compose pull + up -d
#   3. healthy = demo-service /health answers 200 AND the sentinel container stays running
#      AND Sentinel prints a heartbeat
#   4. healthy: save the new tag as current_sha, exit 0
#      not healthy: put the previous tag back, docker compose up -d, exit 1 (the pipeline goes red)

set -euo pipefail

NEW_TAG=${1:?usage: deploy.sh <image-tag> <ecr-registry> [region]}
REGISTRY=${2:?usage: deploy.sh <image-tag> <ecr-registry> [region]}
REGION=${3:-ap-south-1}

APP_DIR=${DEPLOY_APP_DIR:-/opt/sentinel}
COMPOSE_FILE=${DEPLOY_COMPOSE_FILE:-$APP_DIR/docker-compose.aws.yml}
CURRENT_FILE=$APP_DIR/current_sha
PARAM_PATH=/sentinel
HEALTH_URL=http://localhost:5000/health
WAIT_SECONDS=${DEPLOY_WAIT_SECONDS:-60}

log() { echo "$(date -u '+%Y-%m-%d %H:%M:%S')  deploy  $*"; }

compose() { docker compose -p sentinel -f "$COMPOSE_FILE" --env-file "$APP_DIR/.env" "$@"; }

# Read one Parameter Store value; empty if it doesn't exist (Telegram is optional).
param() {
  aws ssm get-parameter --region "$REGION" --with-decryption --name "$PARAM_PATH/$1" \
    --query Parameter.Value --output text 2>/dev/null || true
}

write_env() {  # write_env <tag>
  local token chat
  token=$(param telegram_bot_token)
  chat=$(param telegram_chat_id)
  # umask 077: the file holds the Telegram token, so only root may read it.
  ( umask 077
    cat > "$APP_DIR/.env" <<ENV
AWS_REGION=$REGION
ECR_REGISTRY=$REGISTRY
IMAGE_TAG=$1
LOG_GROUP=/sentinel/app
TELEGRAM_BOT_TOKEN=$token
TELEGRAM_CHAT_ID=$chat
ENV
  )
}

start() {  # start <tag>
  log "starting version $1"
  # Explicit "|| return 1": inside an `if`, bash ignores set -e, so each step checks itself.
  write_env "$1" || return 1
  # Not fatal: ECR keeps only the newest images, so a rollback target may be gone from ECR but still
  # on this box. `up` uses the local copy, and fails by itself if the image is nowhere at all.
  compose pull --quiet || log "pull failed; using the image already on this box, if there is one"
  compose up -d --remove-orphans || return 1
}

healthy() {
  local since=$1
  for _ in $(seq "$WAIT_SECONDS"); do
    if curl -fsS -o /dev/null --max-time 3 "$HEALTH_URL" \
      && [ "$(docker inspect -f '{{.State.Running}}' sentinel 2>/dev/null)" = true ] \
      && grep -q "heartbeat ok" <<<"$(docker logs --since "$since" sentinel 2>&1)"; then
      return 0
    fi
    sleep 1
  done
  return 1
}

mkdir -p "$APP_DIR/data"
PREVIOUS_TAG=$(cat "$CURRENT_FILE" 2>/dev/null || true)
log "running now: ${PREVIOUS_TAG:-nothing}; deploying: $NEW_TAG"

aws ecr get-login-password --region "$REGION" | docker login --username AWS --password-stdin "$REGISTRY" >/dev/null

STARTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
if start "$NEW_TAG" && healthy "$STARTED_AT"; then
  echo "$NEW_TAG" > "$CURRENT_FILE"
  log "OK: $NEW_TAG is healthy"
  compose ps
  exit 0
fi

log "FAILED: $NEW_TAG is not healthy"
compose ps || true
docker logs --tail 30 sentinel 2>&1 || true

if [ -n "$PREVIOUS_TAG" ] && [ "$PREVIOUS_TAG" != "$NEW_TAG" ]; then
  log "ROLLBACK to $PREVIOUS_TAG"
  STARTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  if start "$PREVIOUS_TAG" && healthy "$STARTED_AT"; then
    log "rolled back: $PREVIOUS_TAG is running and healthy again"
  else
    log "ROLLBACK ALSO UNHEALTHY: look at the box with Session Manager"
  fi
else
  log "no earlier version to roll back to"
fi
exit 1
