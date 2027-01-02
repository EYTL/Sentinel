# Sentinel

[![CI](https://github.com/EYTL/Sentinel/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/EYTL/Sentinel/actions/workflows/ci.yml)

**A self-healing uptime and incident monitor.** Sentinel checks your services every few seconds.
When one stops answering, it waits for three failures in a row, restarts the container, records the
outage as an incident with its duration, and sends an alert. Then it watches the service come back.

![Sentinel healing a stopped service](docs/demo.gif)

<sub>Output from a real run, trimmed and replayed at about double speed.</sub>

- **Detects:** HTTP health checks with a timeout, latency in milliseconds, and a clear reason
  (`HTTP 500`, `timeout`, `connection refused`).
- **Heals:** runs `docker restart` after 3 consecutive failures, with a cooldown so a service that
  truly can't recover isn't restarted in a loop.
- **Records:** one JSON line per outage in `incidents.log`, with start, end and duration.
- **Alerts:** every alert goes to a log file, and to Telegram too if you give it a bot token.
- **Reports on itself:** a heartbeat line after every round, so "Sentinel is quiet" can be told apart
  from "Sentinel is dead". If Sentinel crashes, Docker starts it again.
- **Tested:** 36 unit tests, plus a CI smoke test that breaks the demo service on purpose and fails
  unless Sentinel brings it back.

## Architecture

```mermaid
flowchart LR
    subgraph host["Your machine (or an EC2 instance)"]
        subgraph net["Docker Compose network"]
            S["sentinel container<br/>python -m sentinel.main"]
            D["demo-service container<br/>Flask app on port 5000"]
        end
        SOCK[("Docker socket<br/>/var/run/docker.sock")]
        VOL[("sentinel-data volume<br/>incidents.log, alerts.log")]
    end
    TG["Telegram<br/>(optional)"]

    S -- "GET /health every 10s" --> D
    S -- "docker restart demo-service" --> SOCK
    SOCK -. "the host's Docker restarts it" .-> D
    S -- "writes" --> VOL
    S -- "alerts" --> TG
```

Every round, for every service in `config.yaml`:

```
check it ──► UP? ── yes ──► reset the failure count, close any open incident (log + alert)
              │
              no
              ▼
      failure count + 1
              │
      3 in a row? ── no ──► keep watching
              │
             yes
              ▼
open an incident + alert ──► restarted in the last 60s? ── yes ──► wait (cooldown)
                                       │
                                       no
                                       ▼
                             docker restart <container>
```

## Quick start

You need **Git** and **Docker** with Compose v2: Docker Desktop on Windows or macOS, or Docker Engine
on Linux. Make sure Docker is running first: `docker info` should print without an error.

```bash
git clone https://github.com/EYTL/Sentinel.git
cd Sentinel
docker compose up -d --build
docker compose logs -f sentinel
```

The commands are the same in PowerShell on Windows. The first build downloads the Python and Docker
base images, so it can take a minute or two. After that you'll see a status line and a heartbeat
every 10 seconds:

```
Sentinel watching 1 service(s) every 10s (restart after 3 failures, cooldown 60s). Ctrl+C to stop.
2026-12-24 09:16:02  UP    demo-service  HTTP 200  (6.5 ms)
2026-12-24 09:16:02  heartbeat ok services=1 up=1 down=0
2026-12-24 09:16:12  UP    demo-service  HTTP 200  (3.5 ms)
2026-12-24 09:16:12  heartbeat ok services=1 up=1 down=0
```

Open <http://localhost:5000/health> in a browser and you'll see `OK` from the demo service.
Press **Ctrl+C** to stop following the log. The containers keep running in the background.
Times in the log are UTC, because that is the containers' clock.

## The demo: break it, watch it heal

Keep `docker compose logs -f sentinel` running in one terminal, and break the service from a second
one. There are two ways.

**1. Stop the container**

```bash
docker stop demo-service
```

**2. Make it unhealthy while it keeps running**

The demo service has a switch: `/break` makes `/health` answer `500` until the container restarts.

```bash
# Linux, macOS, Git Bash
curl http://localhost:5000/break
```

```powershell
# Windows PowerShell: type curl.exe, because plain "curl" is a different command there
curl.exe http://localhost:5000/break
```

You can also open <http://localhost:5000/break> in a browser.

Either way, within about 30 seconds Sentinel notices, heals and logs it:

```
2026-12-24 09:16:32  DOWN  demo-service  connection refused  (2.2 ms)  [fail 1]
2026-12-24 09:16:32  heartbeat ok services=1 up=0 down=1
2026-12-24 09:16:42  DOWN  demo-service  connection refused  (2.1 ms)  [fail 2]
2026-12-24 09:16:42  heartbeat ok services=1 up=0 down=1
2026-12-24 09:16:52  DOWN  demo-service  connection refused  (2.2 ms)  [fail 3]
2026-12-24 09:16:52  ALERT [log only]  DOWN demo-service: 3 failed checks in a row (connection refused). Incident opened.
2026-12-24 09:16:52  HEAL  demo-service  docker restart demo-service: restarted
2026-12-24 09:16:52  heartbeat ok services=1 up=0 down=1
2026-12-24 09:17:02  UP    demo-service  HTTP 200  (3.8 ms)
2026-12-24 09:17:02  ALERT [log only]  RECOVERED demo-service: back up after 30s down.
2026-12-24 09:17:02  heartbeat ok services=1 up=1 down=0
```

If you break it again less than a minute after a restart, you'll also see the cooldown at work:
Sentinel opens the incident but waits before restarting again.

```
2026-12-24 09:17:42  DOWN  demo-service  HTTP 500  (4.1 ms)  [fail 3]
2026-12-24 09:17:42  ALERT [log only]  DOWN demo-service: 3 failed checks in a row (HTTP 500). Incident opened.
2026-12-24 09:17:42  WAIT  demo-service  restarted recently, next restart allowed in 10s
2026-12-24 09:17:52  DOWN  demo-service  HTTP 500  (3.5 ms)  [fail 4]
2026-12-24 09:17:52  HEAL  demo-service  docker restart demo-service: restarted
2026-12-24 09:18:02  UP    demo-service  HTTP 200  (3.4 ms)
2026-12-24 09:18:02  ALERT [log only]  RECOVERED demo-service: back up after 40s down.
```

See the incident record and the alerts:

```bash
docker compose exec sentinel cat /data/incidents.log
docker compose exec sentinel cat /data/alerts.log
```

```json
{"service": "demo-service", "started": "2026-12-24T09:16:32", "ended": "2026-12-24T09:17:02", "duration_seconds": 30}
{"service": "demo-service", "started": "2026-12-24T09:17:22", "ended": "2026-12-24T09:18:02", "duration_seconds": 40}
```

**Who watches the watcher?** If the Sentinel process itself exits, Docker starts it
again (`restart: unless-stopped` in `docker-compose.yml`), and the incident log survives because it
lives in a volume. You can try it by stopping Sentinel from the inside, as a crash would:

```bash
docker exec sentinel python -c "import os, signal; os.kill(1, signal.SIGINT)"
docker compose logs sentinel     # "Sentinel stopped." and then a fresh "Sentinel watching ..."
```

`docker stop sentinel` and `docker kill sentinel` don't show this, because Docker treats them as a
deliberate stop and leaves the container stopped.

### The same demo on AWS

![Sentinel healing the demo service on EC2](docs/demo-aws.gif)

<sub>Output from a real run on EC2 on 2 January 2027, replayed at 2.5x speed.</sub>

The demo service answered again 23 seconds after `/break`. Sentinel's log says 31 seconds because it
checks every 10 seconds, and counts from its first failed check to its next good one.

### Clean up

```bash
docker compose down        # stop and remove both containers, keep the log volume
docker compose down -v     # the same, and delete the log volume too
```

## Configuration

All settings live in [`config.yaml`](config.yaml). Each value can be overridden by an environment
variable with `${NAME:-default}`, the same syntax as the shell and Docker Compose. That way the same
image runs on a laptop, in Compose and on a server, and no secret is ever written in the repo.

| Variable | Default | What it does |
|---|---|---|
| `SENTINEL_INTERVAL_SECONDS` | `10` | How often every service is checked |
| `SENTINEL_FAILURE_THRESHOLD` | `3` | Failed checks in a row before Sentinel acts |
| `SENTINEL_COOLDOWN_SECONDS` | `60` | Minimum time between two restarts of one container |
| `SENTINEL_INCIDENT_LOG` | `incidents.log` (`/data/incidents.log` in the container) | Where finished incidents are written |
| `SENTINEL_ALERT_LOG` | `alerts.log` (`/data/alerts.log` in the container) | Where every alert is written |
| `DEMO_SERVICE_URL` | `http://localhost:5000/health` (Compose sets `http://demo-service:5000/health`) | The health URL to check |
| `DEMO_SERVICE_CONTAINER` | `demo-service` | The container to restart when it fails |
| `SENTINEL_CONFIG` | the repo's `config.yaml` | Path to a different config file |
| `TELEGRAM_BOT_TOKEN` | empty | Telegram bot token. Empty means alerts go to the log only |
| `TELEGRAM_CHAT_ID` | empty | The Telegram chat that receives the alerts |

To change a setting, copy the example file and edit your copy. `.env` is git-ignored, and Docker
Compose reads it by itself:

```bash
cp .env.example .env        # PowerShell: Copy-Item .env.example .env
# in .env, remove the # in front of a line and change it, e.g. SENTINEL_INTERVAL_SECONDS=5
docker compose up -d        # recreates Sentinel with the new settings
```

**Telegram alerts (optional).** Create a bot with [@BotFather](https://t.me/BotFather), send your bot
one message, and put the bot token and your chat id in `.env`. Without them Sentinel works the same
and writes alerts to the log only.

**Watching more services.** Add an entry under `services:` in `config.yaml` with a `name`, a health
`url` and, if Sentinel should restart it, the `container` name.

## Run Sentinel without Docker (for development)

Sentinel itself can run straight from Python while the demo service runs in Docker. Stop the Compose
stack first with `docker compose down`, because both use the container name `demo-service`.

```bash
docker build -t demo-service ./demo_service
docker run -d --name demo-service -p 5000:5000 demo-service

python -m venv .venv
source .venv/bin/activate    # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m sentinel.main      # Ctrl+C to stop
```

On Windows, if `python` isn't found, try `py` instead. Incidents and alerts are written to
`incidents.log` and `alerts.log` in the repo folder, once the first one happens. When you're done:
`docker rm -f demo-service`.

## Running on AWS

Sentinel ran on one `t3.micro` EC2 instance in Mumbai (`ap-south-1`), built with the Terraform in
[`infra/`](infra/README.md). Measured over its first day, 1 to 2 January 2027:

| What | Result |
|---|---|
| Heartbeat in CloudWatch | 25.4 hours, present in all 305 five-minute windows |
| Incidents | 2, both planned breaks, both healed by Sentinel |
| Alerts | Tested once the alarms were on: one email when the incident opened, one when the alarm cleared |
| Deploys | A merge to `main` that passes CI deploys itself, with no stored AWS keys (OIDC) |

It is a demo, so the instance isn't always on, and only one IP address is allowed to open it.

## Tests and CI

```bash
pip install -r requirements-dev.txt    # inside the virtual environment from above
ruff check .
pytest -q
```

The tests fake the network, the clock and Docker, so they finish in a few seconds and need no
containers. They cover the HTTP check, the failure counter, the restart threshold, the cooldown,
incident durations, alerts, config parsing and the settings from environment variables.

[GitHub Actions](.github/workflows/ci.yml) runs on every pull request and every push to `main`:

1. **Lint and tests:** `ruff check .` and `pytest` on Python 3.11.
2. **Docker images and self-healing smoke test:** builds both images, then runs
   [`scripts/smoke_test.sh`](scripts/smoke_test.sh). It starts the stack, runs
   `docker stop demo-service`, and passes only if Sentinel brings it back and logs the incident.
3. **Terraform fmt and validate:** checks the AWS code in [`infra/`](infra/README.md) with no AWS
   credentials (`init -backend=false`), so nothing is created anywhere.

A second workflow, [Deploy](.github/workflows/deploy.yml), ships `main` to EC2 after CI passes. It
is skipped unless the `AWS_DEPLOY_ROLE_ARN` repository variable is set, as in a fresh fork.

You can run the smoke test yourself on Linux, macOS or Git Bash with `bash scripts/smoke_test.sh`.
It takes under a minute and removes its containers when it's done.

## Project structure

```
Sentinel/
├── sentinel/
│   ├── main.py          the loop: check, count failures, heal, heartbeat; reads the config
│   ├── checks.py        check_http: one GET with a timeout, never raises
│   ├── recover.py       docker restart with a cooldown
│   ├── incidents.py     open and close incidents, one JSON line per outage
│   └── notify.py        alerts to the log and to Telegram, and the .env loader
├── demo_service/
│   ├── app.py           Flask app with /health, /break and /fix
│   └── Dockerfile
├── tests/               36 pytest tests, no network or Docker needed
├── scripts/
│   └── smoke_test.sh    the self-healing test that CI runs
├── docs/
│   ├── demo.gif         the demo at the top of this page
│   ├── demo-aws.gif     the same demo on EC2
│   └── DESIGN.md        design decisions and known limits, with proof
├── .github/workflows/
│   ├── ci.yml           lint, tests, image builds, the smoke test, terraform validate
│   └── deploy.yml       main to EC2: OIDC, ECR, SSM, smoke test, rollback
├── infra/               Terraform for AWS: bootstrap (budget + state bucket), envs/dev, 5 modules
├── deploy/
│   ├── docker-compose.aws.yml  the two containers as they run on EC2 (ECR images, CloudWatch logs)
│   └── deploy.sh        runs on the instance: deploy one version, check it, roll back if unhealthy
├── config.yaml          what to watch and how, with environment overrides
├── docker-compose.yml   Sentinel and the demo service with one command
├── Dockerfile           the Sentinel image: Python 3.11 plus the Docker CLI
└── .env.example         every setting, as a starting point for your own .env
```

## Design decisions

- **Why 3 failures in a row?** One failed check is often a blip: a slow response or a network hiccup.
  Waiting for three (about 30 seconds) avoids restarting a healthy service, and a real outage is
  still fixed in under a minute. The number is a setting.
- **Why a cooldown?** If a service is broken in a way a restart can't fix, restarting it every few
  seconds hides the real error and wastes resources. After one restart Sentinel waits 60 seconds,
  and the alert has already told a human.
- **Why does an incident start at the first failed check?** So its duration is how long users were
  affected, including the time it took to notice, not only the time after Sentinel acted.
- **Why mount the Docker socket?** It is how Sentinel, inside its own container, restarts another
  container. It is also powerful: whoever controls the Sentinel container controls every container
  on the host. That is fine for a demo on your own machine. On a shared server you would put a
  restricted proxy in front of the socket, or run Sentinel directly on the host.
- **What can't it fix?** Anything a restart doesn't cure: bad code or config that fails again at
  once, a database that is down, a full disk, or the host itself going down. For those, the cooldown
  stops the restart loop and the alert brings in a human. Sentinel also has gaps of its own, like
  no second alert when restarts aren't helping.

[docs/DESIGN.md](docs/DESIGN.md) goes deeper: the reasoning behind each choice, a real run against a
service that a restart can't fix, and every known limit with the test that proves it.

## Roadmap

- [x] Detect: HTTP checks with UP and DOWN lines
- [x] Heal: failure counter, restart with cooldown, incident log, alerts
- [x] Prove: 36 tests, CI with lint, image builds and a self-healing smoke test
- [x] Package: Docker image, Docker Compose, settings from the environment, heartbeat
- [x] Deploy to AWS: an EC2 instance built with Terraform, Sentinel's logs and heartbeat in
      CloudWatch, an alarm when the heartbeat stops, and a deploy pipeline with rollback. See
      [infra/README.md](infra/README.md).
- [ ] Prove the teardown: a clean `terraform destroy`, then build it all again
- [ ] More check types: a TCP port, and "is this container running"
- [ ] An alert when a restart itself fails or doesn't help, not only when a service goes down
- [ ] Keep open incidents on disk, so an outage isn't lost if Sentinel restarts in the middle of it
- [ ] Restarts in the background, so one slow restart doesn't pause every other check

## Troubleshooting

- **`Cannot connect to the Docker daemon` or `error during connect`:** Docker isn't running. Start
  Docker Desktop (or `sudo systemctl start docker` on Linux) and try again.
- **`port is already allocated` for port 5000:** something else is using port 5000. On macOS this is
  often AirPlay Receiver. Turn it off in System Settings, or change `"5000:5000"` to `"5050:5000"` in
  `docker-compose.yml` and use port 5050 in the demo commands.
- **`The container name "/demo-service" is already in use`:** an old demo-service container is left
  over. Remove it with `docker rm -f demo-service`, then run `docker compose up -d` again.
- **No `UP` lines after a minute:** run `docker compose ps`; both containers should be running.
  `docker compose logs demo-service` shows the demo service's own output.

<!-- What I learned: write 3 to 5 lines here in your own words before you share the repo. -->
