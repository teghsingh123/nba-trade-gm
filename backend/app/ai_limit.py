"""Limits how many AI GM calls the site, and each visitor, makes each day."""

import hashlib
import hmac
from datetime import date

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import AIUsage, VisitorUsage


def use_ai_call(session: Session, today: date, limit: int) -> bool:
    if limit == 0:
        return False

    statement = (
        insert(AIUsage).values(day=today, calls=1).on_conflict_do_update(index_elements=[AIUsage.day], set_={"calls": AIUsage.calls + 1}, where=AIUsage.calls < limit)
        .returning(AIUsage.calls)
    )
    new_count = session.scalar(statement)  # None if the limit was already reached
    session.commit()
    return new_count is not None


def use_visitor_call(session: Session, today: date, visitor: str, limit: int) -> bool:
    """Count one call for this visitor. False if they already reached today's limit."""
    if limit == 0:
        return False

    statement = (
        insert(VisitorUsage)
        .values(day=today, visitor=visitor, calls=1)
        .on_conflict_do_update(
            index_elements=[VisitorUsage.day, VisitorUsage.visitor],
            set_={"calls": VisitorUsage.calls + 1},
            where=VisitorUsage.calls < limit,
        )
        .returning(VisitorUsage.calls)
    )
    new_count = session.scalar(statement)  # None if the limit was already reached
    session.commit()
    return new_count is not None


def visitor_id(ip: str, today: date, secret: str) -> str:
    """Scramble an IP address, so we can count a visitor without storing who they are.

    The same IP gives the same id all day and a new one tomorrow. The secret matters:
    without it, someone could scramble every possible IP and look for a match.
    """
    return hmac.new(secret.encode(), f"{today} {ip}".encode(), hashlib.sha256).hexdigest()
