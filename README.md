# Sentinel

[![CI](https://github.com/EYTL/Sentinel/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/EYTL/Sentinel/actions/workflows/ci.yml)

A self-healing uptime and incident monitor. It watches services, detects failures,
restarts them automatically, records every incident and sends an alert.

> Status: Phase 0 (skeleton). See [PLAN.md](PLAN.md) for the daily checklist.

## How it works

```
every N seconds
     |
     v
 Is the service OK? --yes--> do nothing
     | no
     v
 Failed 3 times in a row? --no--> keep watching
     | yes
     v
 Restart the container --> record the incident --> send an alert
                      (cooldown before the next restart)
```

## What I'm building it to practise
Linux, Python, Docker, Git, tests (pytest), CI (GitHub Actions) and AWS (EC2).

## Run the tests

```
pip install -r requirements-dev.txt
ruff check .
pytest -q
```

CI runs the same lint and tests on every pull request, builds both Docker images, and runs
`scripts/smoke_test.sh`: it stops `demo-service` on purpose and passes only if Sentinel brings it
back (see `.github/workflows/ci.yml`).

## Run it

With Docker Compose (Sentinel and the demo service, each in its own container):

```
cp .env.example .env              # optional: add your Telegram token and chat id
docker compose up -d --build
docker compose logs -f sentinel   # UP / DOWN lines, plus one heartbeat line per round
docker stop demo-service          # break it: Sentinel restarts it within about 30 seconds
docker compose exec sentinel cat /data/incidents.log
docker compose down
```

Without Docker for Sentinel itself (demo-service still in Docker):

```
pip install -r requirements.txt
python -m sentinel.main
```

Settings live in `config.yaml`, and each one can be overridden by an environment variable
(`${NAME:-default}`), so the same image runs on a laptop and on EC2. `.env.example` lists them all.

## What I learned
TODO (fill in at the end).
