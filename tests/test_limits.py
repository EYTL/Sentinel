"""Gate 5 tests: what Sentinel can't fix, pinned down so the answers in docs/DESIGN.md are proven.

These tests describe today's behaviour on purpose, including its limits. If you improve one of
those limits later (for example by saving open incidents to disk), the matching test here should
fail, and you update it together with docs/DESIGN.md.

1. A service that a restart can't fix: one alert, one restart per cooldown, the incident stays open.
2. A restart that fails sends no extra alert: the first DOWN alert is the only one a human gets.
3. An open incident lives only in memory: if Sentinel restarts mid-outage, the outage leaves no line.

Run them with:  pytest -q
"""

import time

import pytest

from sentinel import incidents, main, notify, recover
from sentinel.checks import CheckResult

DOWN = CheckResult("demo", False, 1.0, "HTTP 500")
UP = CheckResult("demo", True, 1.0, "HTTP 200")
SERVICE = {"name": "demo", "container": "demo-service"}


@pytest.fixture
def world(monkeypatch):
    """Fake alerts, a fake Docker and a fake clock, so five 'minutes' pass in a millisecond."""
    world = {"alerts": [], "restarts": [], "now": 0.0, "restart_works": True}

    def fake_alert(message, log_path=None):
        world["alerts"].append(message)

    def fake_restart(container):
        world["restarts"].append(world["now"])
        return world["restart_works"]

    monkeypatch.setattr(notify, "send_alert", fake_alert)
    monkeypatch.setattr(recover, "restart_container", fake_restart)
    monkeypatch.setattr(time, "monotonic", lambda: world["now"])
    return world


def config_for(tmp_path):
    return {"failure_threshold": 3, "cooldown_seconds": 60, "incident_log": str(tmp_path / "incidents.log")}


def run_checks(world, config, state, result, seconds, interval=10):
    """Feed the same check result every `interval` seconds for `seconds` of fake time."""
    for _ in range(seconds // interval):
        main.handle_result(SERVICE, result, config, state)
        world["now"] += interval


def test_a_service_a_restart_cant_fix_gets_one_restart_per_cooldown_and_one_alert(tmp_path, world):
    # Five minutes of a service that answers 500 no matter how often it is restarted
    # (think: a bad deploy, or a config error that crashes it again at once).
    run_checks(world, config_for(tmp_path), main.new_state(), DOWN, seconds=300)

    # First restart at the 3rd failed check (t=20s), then one every 60s, never more often.
    assert world["restarts"] == [20, 80, 140, 200, 260]
    # One DOWN alert for the whole outage, not one per check or per restart.
    assert len(world["alerts"]) == 1 and world["alerts"][0].startswith("DOWN")
    # The outage isn't over, so nothing is written yet and the incident stays open.
    assert incidents.is_open("demo")
    assert not (tmp_path / "incidents.log").exists()


def test_a_failed_restart_sends_no_extra_alert(tmp_path, world):
    world["restart_works"] = False  # e.g. Docker is down, or the container was deleted

    run_checks(world, config_for(tmp_path), main.new_state(), DOWN, seconds=150)

    assert len(world["restarts"]) == 3  # it kept trying, once per cooldown
    assert len(world["alerts"]) == 1  # but nobody was told that the restarts are failing


def test_an_open_incident_is_lost_if_sentinel_restarts_mid_outage(tmp_path, world):
    config = config_for(tmp_path)
    run_checks(world, config, main.new_state(), DOWN, seconds=40)
    assert incidents.is_open("demo")

    # Sentinel itself restarts (a crash, a deploy, Docker's restart policy): its memory is gone.
    incidents.open_incidents.clear()
    recover.last_restart.clear()
    fresh_state = main.new_state()

    main.handle_result(SERVICE, UP, config, fresh_state)  # the service is back

    # The 40-second outage left no record and no RECOVERED alert.
    assert not (tmp_path / "incidents.log").exists()
    assert len(world["alerts"]) == 1
