"""Tests for how POST /trades uses the AI limits. No database and no Claude: both limits are faked."""

from datetime import date
from types import SimpleNamespace

import pytest

from app import main
from app.config import settings

TODAY = date(2026, 12, 22)


def request(host: str = "10.0.0.1", **headers: str) -> SimpleNamespace:
    """A stand-in for FastAPI's Request, with only the parts we read."""
    return SimpleNamespace(client=SimpleNamespace(host=host), headers=headers)


@pytest.fixture
def calls(monkeypatch) -> list[str]:
    """Which limits were asked, in order. Both say yes unless a test changes that."""
    asked: list[str] = []
    monkeypatch.setattr(settings, "ai_gm_enabled", True)
    monkeypatch.setattr(main, "use_visitor_call", lambda *args: asked.append("visitor") or True)
    monkeypatch.setattr(main, "use_ai_call", lambda *args: asked.append("site") or True)
    return asked


def test_both_limits_are_checked_visitor_first(calls):
    assert main.may_use_ai(None, request(), TODAY) is True
    assert calls == ["visitor", "site"]


def test_blocked_visitor_does_not_use_up_the_sites_calls(calls, monkeypatch):
    monkeypatch.setattr(main, "use_visitor_call", lambda *args: False)
    assert main.may_use_ai(None, request(), TODAY) is False
    assert calls == []


def test_nothing_is_counted_when_the_ai_gm_is_off(calls, monkeypatch):
    monkeypatch.setattr(settings, "ai_gm_enabled", False)
    assert main.may_use_ai(None, request(), TODAY) is False
    assert calls == []


def test_ip_header_is_ignored_unless_we_name_it(monkeypatch):
    """Otherwise anyone could send a new made-up IP each time and never hit the limit."""
    faked = request(**{"x-real-ip": "1.2.3.4"})
    monkeypatch.setattr(settings, "client_ip_header", None)
    assert main.visitor_ip(faked) == "10.0.0.1"
    monkeypatch.setattr(settings, "client_ip_header", "x-real-ip")
    assert main.visitor_ip(faked) == "1.2.3.4"
    assert main.visitor_ip(request()) == "10.0.0.1"
