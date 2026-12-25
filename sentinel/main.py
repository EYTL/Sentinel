"""main.py: the loop that ties everything together.

Phase 1 (this file now): every interval_seconds, check every service in config.yaml
and print a timestamped UP or DOWN line.

Run it from the repo root:  python -m sentinel.main
Stop it with Ctrl+C.
"""

import sys
import time
from datetime import datetime
from pathlib import Path

import yaml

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


def format_line(result):
    """Turn a CheckResult into one status line, e.g.
    2026-12-24 13:05:10  UP    demo-service  HTTP 200  (4.2 ms)
    """
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    state = "UP" if result.ok else "DOWN"
    return f"{timestamp}  {state:<4}  {result.name}  {result.detail}  ({result.latency_ms} ms)"


def run_once(services):
    """Check every service once and print a line for each."""
    for service in services:
        try:
            result = check_service(service)
            print(format_line(result), flush=True)
        except Exception as error:  # one bad entry must never stop the others
            name = service.get("name", "?")
            print(f"{datetime.now():%Y-%m-%d %H:%M:%S}  ERROR {name}  {error}", flush=True)

        # PHASE 2 (Gate 2) goes here: failure counter, restart with cooldown,
        # open/close incidents and alerts. See recover.py, incidents.py, notify.py.


def main(config_path=DEFAULT_CONFIG):
    config = load_config(config_path)
    interval = config.get("interval_seconds", 10)
    services = config.get("services", [])
    print(f"Sentinel watching {len(services)} service(s) every {interval}s. Ctrl+C to stop.", flush=True)
    try:
        while True:
            run_once(services)
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\nSentinel stopped.")


if __name__ == "__main__":
    # Optional: python -m sentinel.main path/to/other-config.yaml
    main(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_CONFIG)
