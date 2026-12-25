"""checks.py: ask a service "are you alive?" and report the answer."""

import time
from dataclasses import dataclass

import requests


@dataclass
class CheckResult:
    """The outcome of one check."""

    name: str          # which service, e.g. "demo-service"
    ok: bool           # True only if the service answered HTTP 200
    latency_ms: float  # how long the check took, in milliseconds
    detail: str        # short reason, e.g. "HTTP 200", "HTTP 500", "timeout"


def check_http(name, url, timeout):
    """Send a GET to url and return a CheckResult. Never raises: a dead service is a normal answer."""
    start = time.perf_counter()
    try:
        response = requests.get(url, timeout=timeout)
        ok = response.status_code == 200
        detail = f"HTTP {response.status_code}"
    except requests.exceptions.Timeout:
        ok, detail = False, "timeout"
    except requests.exceptions.ConnectionError:
        ok, detail = False, "connection refused"
    except requests.exceptions.RequestException as error:
        # Anything else requests can raise, e.g. a malformed URL.
        ok, detail = False, f"error: {type(error).__name__}"
    latency_ms = (time.perf_counter() - start) * 1000
    return CheckResult(name=name, ok=ok, latency_ms=round(latency_ms, 1), detail=detail)
