"""main.py: the loop that ties everything together.

Every interval_seconds, for every service in config.yaml:
1. check it and print a timestamped UP or DOWN line                    (Gate 1)
2. count consecutive failures; a healthy check resets the count to 0   (Gate 2)
3. at failure_threshold: open an incident, alert, restart the container
   (unless it was restarted less than cooldown_seconds ago)
4. when it answers again: close the incident (logged with its duration) and alert

After every round it prints one heartbeat line, e.g.
    2026-12-24 13:05:10  heartbeat ok services=1 up=1 down=0
so whoever reads the logs (you, or CloudWatch on EC2) can tell "Sentinel is alive" apart
from "Sentinel has quietly died".

Settings come from config.yaml, and config.yaml can pull values from environment variables
with ${NAME:-default} (see expand_env below). So the same code and the same Docker image run on
a laptop (the defaults) and in Docker Compose or on EC2 (values set in the environment).

Run it from the repo root:  python -m sentinel.main
Stop it with Ctrl+C.
"""

import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import yaml

from sentinel import incidents, notify, recover
from sentinel.checks import check_http

# config.yaml sits one folder above this file, at the repo root.
# SENTINEL_CONFIG points somewhere else, e.g. a config file mounted into the container.
DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config.yaml"

# ${NAME} or ${NAME:-default}. NAME is capital letters, digits and underscores, like a shell variable.
ENV_PATTERN = re.compile(r"\$\{([A-Z0-9_]+)(?::-([^}]*))?\}")


def config_path():
    """Which config file to read: $SENTINEL_CONFIG if it is set, otherwise the repo's config.yaml."""
    return os.environ.get("SENTINEL_CONFIG") or DEFAULT_CONFIG


def expand_env(text, env=None):
    """Replace ${NAME:-default} with the value of NAME, or with default when NAME is unset or empty.

    ${NAME} with no default must be set, otherwise this raises a clear error instead of
    starting Sentinel with half a config. Docker Compose and the shell use the same syntax.
    """
    env = os.environ if env is None else env

    def replace(match):
        name, default = match.group(1), match.group(2)
        value = env.get(name, "")
        if value:
            return value
        if default is not None:
            return default
        raise ValueError(f"config needs the environment variable {name}, and it is not set")

    return ENV_PATTERN.sub(replace, text)


def load_config(path=None, env=None):
    """Read the config file, fill in ${...} from the environment, and return it as a dictionary.

    The text is filled in BEFORE YAML reads it, so "${SENTINEL_INTERVAL_SECONDS:-10}" becomes
    the number 10, not the string "10".
    """
    path = config_path() if path is None else path
    with open(path, encoding="utf-8") as file:
        text = file.read()
    return yaml.safe_load(expand_env(text, env))


def check_service(service):
    """Run the right kind of check for one service from the config."""
    kind = service.get("type", "http")
    if kind == "http":
        return check_http(service["name"], service["url"], service.get("timeout_seconds", 5))
    raise ValueError(f"unknown check type: {kind}")


def stamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def format_line(result, failures=0):
    """Turn a CheckResult into one status line, e.g.
    2026-12-24 13:05:10  UP    demo-service  HTTP 200  (4.2 ms)
    2026-12-24 13:05:20  DOWN  demo-service  HTTP 500  (3.1 ms)  [fail 2]
    """
    state = "UP" if result.ok else "DOWN"
    line = f"{stamp()}  {state:<4}  {result.name}  {result.detail}  ({result.latency_ms} ms)"
    if failures:
        line += f"  [fail {failures}]"
    return line


def update_failures(failures, name, ok):
    """The failure counter: +1 on a failed check, back to 0 on a good one. Returns the new count."""
    failures[name] = 0 if ok else failures.get(name, 0) + 1
    return failures[name]


def handle_result(service, result, config, state):
    """Decide what to do after one check. Returns a list of short action words (handy for tests).

    state holds what we remember between loops:
      state["failures"][name]       consecutive failed checks
      state["first_failure"][name]  when the current run of failures began
    """
    name = service["name"]
    threshold = config.get("failure_threshold", 3)
    cooldown = config.get("cooldown_seconds", 60)
    log_path = config.get("incident_log", "incidents.log")
    alert_log = config.get("alert_log", "alerts.log")
    actions = []

    count = update_failures(state["failures"], name, result.ok)

    if result.ok:
        state["first_failure"].pop(name, None)
        record = incidents.close_incident(name, log_path)
        if record:
            notify.send_alert(
                f"RECOVERED {name}: back up after {record['duration_seconds']}s down.", log_path=alert_log
            )
            actions.append("closed")
        return actions

    if count == 1:
        state["first_failure"][name] = datetime.now()

    if count < threshold:
        return actions  # one or two blips: keep watching, don't panic yet

    # From here on the service has failed `threshold` checks in a row.
    if incidents.open_incident(name, started=state["first_failure"].get(name)):
        notify.send_alert(
            f"DOWN {name}: {count} failed checks in a row ({result.detail}). Incident opened.", log_path=alert_log
        )
        actions.append("opened")

    container = service.get("container")
    if not container:
        return actions  # nothing we can restart; the alert has told a human

    outcome = recover.try_restart(container, cooldown, restart=recover.restart_container)
    if outcome == "cooldown":
        wait = round(recover.seconds_until_allowed(container, cooldown))
        print(f"{stamp()}  WAIT  {name}  restarted recently, next restart allowed in {wait}s", flush=True)
    else:
        print(f"{stamp()}  HEAL  {name}  docker restart {container}: {outcome}", flush=True)
    actions.append(outcome)
    return actions


def new_state():
    return {"failures": {}, "first_failure": {}}


def run_once(services, config, state):
    """Check every service once, print a line for each, and heal what needs healing.

    Returns (up, down): how many services answered and how many didn't, for the heartbeat.
    A service whose check crashed counts as down.
    """
    up = down = 0
    for service in services:
        try:
            result = check_service(service)
            count = 0 if result.ok else state["failures"].get(service["name"], 0) + 1
            print(format_line(result, count), flush=True)
            if result.ok:
                up += 1
            else:
                down += 1
            handle_result(service, result, config, state)
        except Exception as error:  # one bad entry must never stop the others
            name = service.get("name", "?")
            print(f"{stamp()}  ERROR {name}  {error}", flush=True)
            down += 1
    return up, down


def heartbeat_line(services, up, down):
    """One line per round that says "the loop is still running", e.g.
    2026-12-24 13:05:10  heartbeat ok services=1 up=1 down=0

    "ok" is about Sentinel itself, not the services: if these lines stop, Sentinel is dead.
    key=value pairs are easy for CloudWatch Logs to filter and count later.
    """
    return f"{stamp()}  heartbeat ok services={services} up={up} down={down}"


def main(path=None):
    notify.load_env_file()  # picks up TELEGRAM_* (and any SENTINEL_* setting) from .env if you made one
    config = load_config(path)
    interval = config.get("interval_seconds", 10)
    services = config.get("services", [])
    state = new_state()
    print(
        f"Sentinel watching {len(services)} service(s) every {interval}s "
        f"(restart after {config.get('failure_threshold', 3)} failures, "
        f"cooldown {config.get('cooldown_seconds', 60)}s). Ctrl+C to stop.",
        flush=True,
    )
    try:
        while True:
            up, down = run_once(services, config, state)
            print(heartbeat_line(len(services), up, down), flush=True)
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\nSentinel stopped.")


if __name__ == "__main__":
    # Optional: python -m sentinel.main path/to/other-config.yaml
    main(sys.argv[1] if len(sys.argv) > 1 else None)
