#!/usr/bin/env bash
# smoke_test.sh: the boss fight, automated. Starts both containers, breaks demo-service on
# purpose, and passes only if Sentinel (inside its own container) brings it back, logs the
# incident and keeps printing heartbeats. CI runs this on every pull request.
#
# Run it from the repo root:  bash scripts/smoke_test.sh
# It uses a 2-second check interval so the whole thing takes about 30 seconds.

set -euo pipefail

export SENTINEL_INTERVAL_SECONDS=2
export SENTINEL_FAILURE_THRESHOLD=3
export SENTINEL_COOLDOWN_SECONDS=30

cleanup() {
  echo "--- Sentinel's log ---"
  docker compose logs sentinel || true
  docker compose down -v >/dev/null 2>&1 || true
}
trap cleanup EXIT

wait_for() {  # wait_for <seconds> <description> <command...>
  local seconds=$1 what=$2
  shift 2
  for _ in $(seq "$seconds"); do
    if "$@" >/dev/null 2>&1; then
      echo "ok: $what"
      return 0
    fi
    sleep 1
  done
  echo "FAILED: $what (gave up after ${seconds}s)"
  return 1
}

docker compose up -d

wait_for 60 "Sentinel sees demo-service as UP" \
  sh -c 'docker compose logs sentinel | grep -q "UP    demo-service"'
wait_for 30 "heartbeat lines appear" \
  sh -c 'docker compose logs sentinel | grep -q "heartbeat ok services=1"'

echo "Breaking it: docker stop demo-service"
docker stop demo-service >/dev/null

wait_for 60 "Sentinel restarts demo-service and it answers again" \
  sh -c 'docker compose logs sentinel | grep -q "RECOVERED demo-service"'
wait_for 10 "demo-service is running" \
  sh -c '[ "$(docker inspect -f "{{.State.Running}}" demo-service)" = true ]'
wait_for 10 "the incident is in /data/incidents.log" \
  docker compose exec -T sentinel grep -q '"service": "demo-service"' /data/incidents.log

echo "Smoke test passed."
