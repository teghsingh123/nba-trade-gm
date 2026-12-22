"""Limits how many AI GM calls the site makes each day."""

from datetime import date

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models import AIUsage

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
