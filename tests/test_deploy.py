"""Deploy-prep tests: settings from the environment, the heartbeat, and no secrets in the image.

1. ${NAME:-default} uses the default when NAME is unset, and the env value when it is set.
2. ${NAME} with no default fails loudly when NAME is missing.
3. config.yaml really reads its settings from the environment, with the right types.
4. SENTINEL_CONFIG picks a different config file.
5. Alerts go to the alert log the config names.
6. The heartbeat line, and the up/down counts it is built from.
7. .dockerignore keeps .env (the Telegram token) out of the Docker image.

Run them with:  pytest -q
"""

from pathlib import Path

import pytest

from sentinel import main, notify
from sentinel.checks import CheckResult

REPO = Path(__file__).resolve().parent.parent


# ---- 1 and 2: expand_env ----

def test_default_is_used_when_the_variable_is_unset_or_empty():
    assert main.expand_env("url: ${DEMO_URL:-http://localhost:5000}", env={}) == "url: http://localhost:5000"
    assert main.expand_env("x: ${X:-7}", env={"X": ""}) == "x: 7"


def test_environment_value_wins_over_the_default():
    env = {"DEMO_URL": "http://demo-service:5000/health"}
    assert main.expand_env("url: ${DEMO_URL:-http://localhost:5000}", env=env) == "url: http://demo-service:5000/health"


def test_required_variable_that_is_missing_is_a_clear_error():
    with pytest.raises(ValueError, match="TELEGRAM_CHAT_ID"):
        main.expand_env("chat: ${TELEGRAM_CHAT_ID}", env={})


# ---- 3 and 4: the real config.yaml and SENTINEL_CONFIG ----

def test_repo_config_defaults_work_on_a_laptop():
    config = main.load_config(env={})

    assert config["interval_seconds"] == 10  # a number, not the string "10"
    assert config["incident_log"] == "incidents.log"
    assert config["alert_log"] == "alerts.log"
    assert config["services"][0]["url"] == "http://localhost:5000/health"
    assert config["services"][0]["container"] == "demo-service"


def test_repo_config_takes_compose_settings_from_the_environment():
    env = {
        "SENTINEL_INTERVAL_SECONDS": "2",
        "SENTINEL_INCIDENT_LOG": "/data/incidents.log",
        "SENTINEL_ALERT_LOG": "/data/alerts.log",
        "DEMO_SERVICE_URL": "http://demo-service:5000/health",
    }

    config = main.load_config(env=env)

    assert config["interval_seconds"] == 2
    assert config["incident_log"] == "/data/incidents.log"
    assert config["alert_log"] == "/data/alerts.log"
    assert config["services"][0]["url"] == "http://demo-service:5000/health"


def test_sentinel_config_points_at_another_file(tmp_path, monkeypatch):
    other = tmp_path / "ec2.yaml"
    other.write_text("interval_seconds: 30\nservices: []\n")
    monkeypatch.setenv("SENTINEL_CONFIG", str(other))

    assert main.load_config()["interval_seconds"] == 30


# ---- 5: alerts go where the config says ----

def test_alerts_are_written_to_the_configured_alert_log(tmp_path, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    monkeypatch.setattr(main.recover, "restart_container", lambda name: True)
    alert_log = tmp_path / "logs" / "alerts.log"  # the logs/ folder doesn't exist yet
    config = {
        "failure_threshold": 1,
        "cooldown_seconds": 60,
        "incident_log": str(tmp_path / "logs" / "incidents.log"),
        "alert_log": str(alert_log),
    }
    service = {"name": "demo", "container": "demo-service"}

    main.handle_result(service, CheckResult("demo", False, 1.0, "HTTP 500"), config, main.new_state())

    assert "DOWN demo" in alert_log.read_text()


# ---- 6: the heartbeat ----

def test_heartbeat_line_says_alive_and_counts_services():
    line = main.heartbeat_line(services=2, up=1, down=1)
    assert line.endswith("heartbeat ok services=2 up=1 down=1")


def test_run_once_counts_up_down_and_crashed_checks(tmp_path, monkeypatch):
    monkeypatch.setattr(notify, "send_alert", lambda message, log_path=None: None)

    def fake_check_http(name, url, timeout):
        return CheckResult(name, name == "good", 1.0, "HTTP 200" if name == "good" else "HTTP 500")

    monkeypatch.setattr(main, "check_http", fake_check_http)
    services = [
        {"name": "good", "url": "http://a.test/"},
        {"name": "bad", "url": "http://b.test/"},
        {"name": "broken", "type": "postgres"},  # its check raises: counts as down
    ]
    config = {"incident_log": str(tmp_path / "i.log"), "alert_log": str(tmp_path / "a.log")}

    assert main.run_once(services, config, main.new_state()) == (1, 2)


# ---- 7: no secrets in the image ----

def test_dockerignore_keeps_the_env_file_out_of_the_image():
    ignored = (REPO / ".dockerignore").read_text().split()
    assert ".env" in ignored
