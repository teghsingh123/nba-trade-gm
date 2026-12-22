"""Tests for the daily AI limit (app/ai_limit.py). They need the real database."""

from datetime import date, timedelta

import pytest
from sqlalchemy import delete
from sqlalchemy.exc import OperationalError

from app.ai_limit import use_ai_call
from app.db import SessionLocal
from app.models import AIUsage

DAY = date(1900, 1, 1)  # long ago, so tests never touch the real count
NEXT_DAY = DAY + timedelta(days=1)


@pytest.fixture
def session():
    """A database session with no calls counted on the test days."""
    with SessionLocal() as s:
        clear = delete(AIUsage).where(AIUsage.day.in_([DAY, NEXT_DAY]))
        try:
            s.execute(clear)
            s.commit()
        except OperationalError:
            pytest.skip("database is not running (start it with docker)")
        yield s
        s.execute(clear)
        s.commit()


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
