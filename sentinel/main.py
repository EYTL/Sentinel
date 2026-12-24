"""main.py: the loop that ties everything together.

Every interval_seconds, for every service in config.yaml:
1. check it and print a timestamped UP or DOWN line                    (Gate 1)
2. count consecutive failures; a healthy check resets the count to 0   (Gate 2)
3. at failure_threshold: open an incident, alert, restart the container
   (unless it was restarted less than cooldown_seconds ago)
4. when it answers again: close the incident (logged with its duration) and alert

Run it from the repo root:  python -m sentinel.main
Stop it with Ctrl+C.
"""

import sys
import time
from datetime import datetime
from pathlib import Path

import yaml

from sentinel import incidents, notify, recover
from sentinel.checks import check_http

# config.yaml sits one folder above this file, at the repo root.
DEFAULT_CONFIG = Path(__file__).resolve().parent.parent / "config.yaml"


def load_config(path=DEFAULT_CONFIG):
    """Read config.yaml and return it as a dictionary."""
    with open(path, encoding="utf-8") as file:
        return yaml.safe_load(file)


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
    actions = []

    count = update_failures(state["failures"], name, result.ok)

    if result.ok:
        state["first_failure"].pop(name, None)
        record = incidents.close_incident(name, log_path)
        if record:
            notify.send_alert(f"RECOVERED {name}: back up after {record['duration_seconds']}s down.")
            actions.append("closed")
        return actions

    if count == 1:
        state["first_failure"][name] = datetime.now()

    if count <= threshold:
        return actions  # one or two blips: keep watching, don't panic yet

    # From here on the service has failed `threshold` checks in a row.
    if incidents.open_incident(name, started=state["first_failure"].get(name)):
        notify.send_alert(f"DOWN {name}: {count} failed checks in a row ({result.detail}). Incident opened.")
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
    """Check every service once, print a line for each, and heal what needs healing."""
    for service in services:
        try:
            result = check_service(service)
            count = 0 if result.ok else state["failures"].get(service["name"], 0) + 1
            print(format_line(result, count), flush=True)
            handle_result(service, result, config, state)
        except Exception as error:  # one bad entry must never stop the others
            name = service.get("name", "?")
            print(f"{stamp()}  ERROR {name}  {error}", flush=True)


def main(config_path=DEFAULT_CONFIG):
    notify.load_env_file()  # picks up TELEGRAM_* from .env if you made one
    config = load_config(config_path)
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
            run_once(services, config, state)
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\nSentinel stopped.")


if __name__ == "__main__":
    # Optional: python -m sentinel.main path/to/other-config.yaml
    main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_CONFIG)
