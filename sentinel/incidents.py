"""incidents.py: keep a record of every outage.

An incident is "service X was down from time A to time B".
- open_incident(name)   remembers when the outage started (only once, not on every failed check).
- close_incident(name)  works out how long it was down and appends ONE line to incidents.log:
      {"service": "demo-service", "started": "...", "ended": "...", "duration_seconds": 64}
"""

import json
from datetime import datetime
from pathlib import Path

# service name -> datetime the outage started. Only services that are down right now are in here.
open_incidents = {}


def is_open(service_name):
    """True while an incident for this service is open."""
    return service_name in open_incidents


def open_incident(service_name, started=None):
    """Open an incident. Returns True if it was newly opened, False if one was already open.

    started: when the outage really began (main.py passes the time of the FIRST failed check,
    so the duration includes the time it took us to notice). Defaults to now.
    """
    if service_name in open_incidents:
        return False
    open_incidents[service_name] = started or datetime.now()
    return True


def close_incident(service_name, log_path, ended=None):
    """Close the open incident, append it to log_path, and return it as a dict.

    Returns None if nothing was open (a healthy service has nothing to close).
    """
    started = open_incidents.pop(service_name, None)
    if started is None:
        return None
    ended = ended or datetime.now()
    record = {
        "service": service_name,
        "started": started.isoformat(timespec="seconds"),
        "ended": ended.isoformat(timespec="seconds"),
        "duration_seconds": round((ended - started).total_seconds()),
    }
    # The folder may not exist yet, e.g. /data in a fresh container volume.
    Path(log_path).parent.mkdir(parents=True, exist_ok=True)
    # "a" = append: every incident adds a line, nothing older is ever overwritten.
    with open(log_path, "a", encoding="utf-8") as file:
        file.write(json.dumps(record) + "\n")
    return record
