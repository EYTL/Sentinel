"""Gate 2 tests: failure counter, cooldown, incident log and alerts. Run with:  pytest -q

No Docker and no waiting: time is passed in by hand, and restarts and alerts are faked.
"""

import json
from datetime import datetime, timedelta

import pytest

from sentinel import incidents, main, notify, recover
from sentinel.checks import CheckResult


@pytest.fixture(autouse=True)
def clean_memory():
    """Each test starts with no open incidents and no past restarts."""
    incidents.open_incidents.clear()
    recover.last_restart.clear()
    yield
    incidents.open_incidents.clear()
    recover.last_restart.clear()


# ---- failure counter ----

def test_failure_counter_climbs_and_resets():
    failures = {}
    assert main.update_failures(failures, "demo", ok=False) == 1
    assert main.update_failures(failures, "demo", ok=False) == 2
    assert main.update_failures(failures, "demo", ok=False) == 3
    assert main.update_failures(failures, "demo", ok=True) == 0


# ---- cooldown ----

def test_cooldown_refuses_a_second_restart_too_soon():
    calls = []
    fake_restart = lambda name: calls.append(name) or True

    assert recover.try_restart("demo", 60, now=1000, restart=fake_restart) == "restarted"
    assert recover.try_restart("demo", 60, now=1030, restart=fake_restart) == "cooldown"
    assert recover.try_restart("demo", 60, now=1061, restart=fake_restart) == "restarted"
    assert calls == ["demo", "demo"]  # the middle call never reached Docker


def test_a_failed_restart_still_starts_the_cooldown():
    assert recover.try_restart("demo", 60, now=0, restart=lambda name: False) == "failed"
    assert recover.try_restart("demo", 60, now=10, restart=lambda name: True) == "cooldown"


def test_restart_container_without_docker_returns_false(monkeypatch):
    def no_docker(*args, **kwargs):
        raise FileNotFoundError("docker")
    monkeypatch.setattr(recover.subprocess, "run", no_docker)
    assert recover.restart_container("demo") is False


# ---- incident log ----

def test_incident_opens_once_and_logs_its_duration(tmp_path):
    log = tmp_path / "incidents.log"
    start = datetime(2026, 12, 24, 10, 0, 0)

    assert incidents.open_incident("demo", started=start) is True
    assert incidents.open_incident("demo") is False  # already open: no second incident

    record = incidents.close_incident("demo", log, ended=start + timedelta(seconds=64))
    assert record["duration_seconds"] == 64

    lines = log.read_text().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0]) == record


def test_closing_when_nothing_is_open_does_nothing(tmp_path):
    log = tmp_path / "incidents.log"
    assert incidents.close_incident("demo", log) is None
    assert not log.exists()


# ---- the whole decision, wired together ----

def test_threshold_then_restart_then_recover(tmp_path, monkeypatch):
    alerts, restarts = [], []
    monkeypatch.setattr(notify, "send_alert", lambda message: alerts.append(message))
    monkeypatch.setattr(recover, "restart_container", lambda name: restarts.append(name) or True)

    service = {"name": "demo", "container": "demo-service"}
    config = {"failure_threshold": 3, "cooldown_seconds": 60, "incident_log": str(tmp_path / "incidents.log")}
    state = main.new_state()
    down = CheckResult("demo", False, 1.0, "HTTP 500")
    up = CheckResult("demo", True, 1.0, "HTTP 200")

    assert main.handle_result(service, down, config, state) == []
    assert main.handle_result(service, down, config, state) == []
    assert main.handle_result(service, down, config, state) == ["opened", "restarted"]
    assert main.handle_result(service, down, config, state) == ["cooldown"]  # no restart loop
    assert main.handle_result(service, up, config, state) == ["closed"]

    assert restarts == ["demo-service"]
    assert len(alerts) == 2 and alerts[0].startswith("DOWN") and alerts[1].startswith("RECOVERED")
    assert len((tmp_path / "incidents.log").read_text().splitlines()) == 1


# ---- alerts ----

def test_alert_without_token_is_log_only(tmp_path, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    log = tmp_path / "alerts.log"
    assert notify.send_alert("hello", log_path=log) == "log only"
    assert "hello" in log.read_text()


def test_alert_with_token_posts_to_telegram(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "FAKE-TOKEN")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    sent = {}

    class Ok:
        status_code = 200

    def fake_post(url, data, timeout):
        sent.update(url=url, data=data)
        return Ok()

    monkeypatch.setattr(notify.requests, "post", fake_post)
    assert notify.send_alert("hello", log_path=tmp_path / "alerts.log") == "telegram"
    assert sent["data"] == {"chat_id": "42", "text": "hello"}
    assert "FAKE-TOKEN" not in (tmp_path / "alerts.log").read_text()


def test_telegram_down_does_not_crash(tmp_path, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "FAKE-TOKEN")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")

    def no_internet(*args, **kwargs):
        raise notify.requests.exceptions.ConnectionError("https://api.telegram.org/botFAKE-TOKEN/...")

    monkeypatch.setattr(notify.requests, "post", no_internet)
    log = tmp_path / "alerts.log"
    assert notify.send_alert("hello", log_path=log) == "telegram failed (logged only)"
    assert "FAKE-TOKEN" not in log.read_text()
