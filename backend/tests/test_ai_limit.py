"""Tests for the daily AI limits (app/ai_limit.py). Most need the real database."""

from datetime import date, timedelta

import pytest
from sqlalchemy import delete
from sqlalchemy.exc import OperationalError

from app.ai_limit import use_ai_call, use_visitor_call, visitor_id
from app.db import SessionLocal
from app.models import AIUsage, VisitorUsage

DAY = date(1900, 1, 1)  # long ago, so tests never touch the real count
NEXT_DAY = DAY + timedelta(days=1)


@pytest.fixture
def session():
    """A database session with no calls counted on the test days."""
    with SessionLocal() as s:

        def clear() -> None:
            for table in (AIUsage, VisitorUsage):
                s.execute(delete(table).where(table.day.in_([DAY, NEXT_DAY])))
            s.commit()

        try:
            clear()
        except OperationalError:
            pytest.skip("database is not running (start it with docker)")
        yield s
        clear()


def test_stops_at_the_limit(session):
    assert use_ai_call(session, DAY, 2) is True
    assert use_ai_call(session, DAY, 2) is True
    assert use_ai_call(session, DAY, 2) is False


def test_next_day_starts_over(session):
    use_ai_call(session, DAY, 1)
    assert use_ai_call(session, DAY, 1) is False
    assert use_ai_call(session, NEXT_DAY, 1) is True


def test_limit_of_zero_allows_nothing(session):
    assert use_ai_call(session, DAY, 0) is False


# --- per visitor ----------------------------------------------------------------


def test_visitor_stops_at_their_limit(session):
    assert use_visitor_call(session, DAY, "visitor-a", 2) is True
    assert use_visitor_call(session, DAY, "visitor-a", 2) is True
    assert use_visitor_call(session, DAY, "visitor-a", 2) is False


def test_one_visitor_does_not_block_another(session):
    use_visitor_call(session, DAY, "visitor-a", 1)
    assert use_visitor_call(session, DAY, "visitor-a", 1) is False
    assert use_visitor_call(session, DAY, "visitor-b", 1) is True


def test_visitor_starts_over_the_next_day(session):
    use_visitor_call(session, DAY, "visitor-a", 1)
    assert use_visitor_call(session, NEXT_DAY, "visitor-a", 1) is True


def test_visitor_id_hides_the_ip_but_tells_visitors_apart():
    a = visitor_id("203.0.113.5", DAY, "secret")
    assert a == visitor_id("203.0.113.5", DAY, "secret")
    assert "203.0.113.5" not in a
    others = {
        visitor_id("203.0.113.6", DAY, "secret"),
        visitor_id("203.0.113.5", NEXT_DAY, "secret"),
        visitor_id("203.0.113.5", DAY, "another secret"),
    }
    assert a not in others and len(others) == 3
