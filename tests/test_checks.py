"""Tests for checks.py. Run them with:  pytest -q

requests.get is replaced with a fake (pytest's monkeypatch), so no real website is needed.
"""

import requests

from sentinel import checks


class FakeResponse:
    def __init__(self, status_code):
        self.status_code = status_code


def fake_get_returning(status_code):
    def fake_get(url, timeout):
        return FakeResponse(status_code)
    return fake_get


def fake_get_raising(error):
    def fake_get(url, timeout):
        raise error
    return fake_get


def test_http_200_is_ok(monkeypatch):
    monkeypatch.setattr(checks.requests, "get", fake_get_returning(200))
    result = checks.check_http("demo", "http://example.test/health", 3)
    assert result.ok is True
    assert result.detail == "HTTP 200"
    assert result.latency_ms >= 0


def test_http_500_is_down(monkeypatch):
    monkeypatch.setattr(checks.requests, "get", fake_get_returning(500))
    result = checks.check_http("demo", "http://example.test/health", 3)
    assert result.ok is False
    assert result.detail == "HTTP 500"


def test_connection_refused_is_down_not_a_crash(monkeypatch):
    monkeypatch.setattr(checks.requests, "get", fake_get_raising(requests.exceptions.ConnectionError()))
    result = checks.check_http("demo", "http://localhost:1", 3)
    assert result.ok is False
    assert result.detail == "connection refused"


def test_timeout_is_down_not_a_crash(monkeypatch):
    monkeypatch.setattr(checks.requests, "get", fake_get_raising(requests.exceptions.Timeout()))
    result = checks.check_http("demo", "http://example.test/slow", 3)
    assert result.ok is False
    assert result.detail == "timeout"


def test_real_dead_port_does_not_crash():
    # Nothing listens on port 1, so this is a real connection failure.
    result = checks.check_http("dead", "http://localhost:1", 2)
    assert result.ok is False
