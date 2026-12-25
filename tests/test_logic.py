"""Gate 3 tests: config parsing, the restart threshold, and the main loop's safety nets.

PLAN.md asks for 5 tests: failure counter, cooldown, incident duration, config parse and one
faked check. Gates 1 and 2 already cover the counter, the cooldown, the duration and the faked
checks (see test_checks.py and test_healing.py). This file fills the gaps:

1. config.yaml loads and has the keys and values Sentinel needs.
2. A config file at another path loads too.
3. No restart at 1 or 2 failures, a restart at exactly 3 (and the threshold comes from the config).
4. A single healthy check in between resets the count, so scattered blips never cause a restart.
5. A service with no container gets an incident and an alert, but no restart.
6. An unknown check type is a clear error, and one bad entry in the loop never stops the others.

Run them with:  pytest -q
"""

import pytest

from sentinel import main, notify, recover
from sentinel.checks import CheckResult

DOWN = CheckResult("demo", False, 1.0, "HTTP 500")
UP = CheckResult("demo", True, 1.0, "HTTP 200")


@pytest.fixture
def fakes(monkeypatch):
    """Swap out alerts and Docker so tests never message anyone or touch a container."""
    calls = {"alerts": [], "restarts": []}

    def fake_alert(message, log_path=None):
        calls["alerts"].append(message)

    def fake_restart(container):
        calls["restarts"].append(container)
        return True

    monkeypatch.setattr(notify, "send_alert", fake_alert)
    monkeypatch.setattr(recover, "restart_container", fake_restart)
    return calls


def config_for(tmp_path, threshold=3):
    return {"failure_threshold": threshold, "cooldown_seconds": 60, "incident_log": str(tmp_path / "incidents.log")}


# ---- 1 and 2: config parse ----

def test_repo_config_yaml_has_what_sentinel_needs():
    config = main.load_config()  # the real config.yaml at the repo root

    for key in ("interval_seconds", "failure_threshold", "cooldown_seconds", "incident_log", "services"):
        assert key in config, f"config.yaml is missing {key}"

    assert config["interval_seconds"] > 0
    assert config["failure_threshold"] >= 1
    assert config["cooldown_seconds"] >= 0
    assert len(config["services"]) >= 1

    for service in config["services"]:
        assert service["name"]
        assert service.get("type", "http") == "http"
        assert service["url"].startswith("http")


def test_load_config_reads_any_path(tmp_path):
    path = tmp_path / "other.yaml"
    path.write_text("interval_seconds: 2\nservices:\n  - name: api\n    url: http://localhost:8000/\n")

    config = main.load_config(path)

    assert config["interval_seconds"] == 2
    assert config["services"][0]["name"] == "api"


# ---- 3 and 4: the threshold ----

def test_no_restart_at_one_or_two_failures_restart_at_three(tmp_path, fakes):
    service = {"name": "demo", "container": "demo-service"}
    config = config_for(tmp_path)
    state = main.new_state()

    assert main.handle_result(service, DOWN, config, state) == []  # failure 1
    assert main.handle_result(service, DOWN, config, state) == []  # failure 2
    assert fakes["restarts"] == []

    assert main.handle_result(service, DOWN, config, state) == ["opened", "restarted"]  # failure 3
    assert fakes["restarts"] == ["demo-service"]


def test_threshold_comes_from_the_config(tmp_path, fakes):
    service = {"name": "demo", "container": "demo-service"}
    config = config_for(tmp_path, threshold=5)
    state = main.new_state()

    for _ in range(4):
        assert main.handle_result(service, DOWN, config, state) == []
    assert main.handle_result(service, DOWN, config, state) == ["opened", "restarted"]


def test_scattered_blips_never_reach_the_threshold(tmp_path, fakes):
    service = {"name": "demo", "container": "demo-service"}
    config = config_for(tmp_path)
    state = main.new_state()

    for result in (DOWN, DOWN, UP, DOWN, DOWN, UP, DOWN):
        main.handle_result(service, result, config, state)

    assert fakes["restarts"] == []
    assert fakes["alerts"] == []
    assert state["failures"]["demo"] == 1


# ---- 5: nothing to restart ----

def test_service_without_container_alerts_but_does_not_restart(tmp_path, fakes):
    service = {"name": "external-site"}  # no "container" key
    config = config_for(tmp_path)
    state = main.new_state()

    for _ in range(3):
        actions = main.handle_result(service, DOWN, config, state)

    assert actions == ["opened"]
    assert fakes["restarts"] == []
    assert len(fakes["alerts"]) == 1 and fakes["alerts"][0].startswith("DOWN")


# ---- 6: the loop's safety nets ----

def test_unknown_check_type_is_a_clear_error():
    with pytest.raises(ValueError, match="unknown check type"):
        main.check_service({"name": "db", "type": "postgres"})


def test_one_bad_service_does_not_stop_the_others(tmp_path, fakes, monkeypatch, capsys):
    checked = []

    def fake_check_http(name, url, timeout):
        checked.append(name)
        return CheckResult(name, True, 1.0, "HTTP 200")

    monkeypatch.setattr(main, "check_http", fake_check_http)
    services = [
        {"name": "broken", "type": "postgres"},  # makes check_service raise
        {"name": "good", "url": "http://example.test/health"},
    ]

    main.run_once(services, config_for(tmp_path), main.new_state())

    output = capsys.readouterr().out
    assert "ERROR broken" in output
    assert "UP    good" in output
    assert checked == ["good"]
