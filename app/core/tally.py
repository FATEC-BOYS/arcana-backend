"""Numbers of each day, without saying whose they are. They stay when an account is deleted."""

import logging
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import insert_into
from app.db.models import Tally, now

logger = logging.getLogger(__name__)


def today() -> str:
    """The day of who reads the numbers, not the one of the server."""
    zone = ZoneInfo(get_settings().report_timezone)
    return datetime.fromtimestamp(now(), UTC).astimezone(zone).date().isoformat()


def add(db: Session, counts: dict[str, int]) -> None:
    """Counts inside the transaction of what happened: both are kept, or neither.

    The names come from the code. Nothing that a person wrote may be in one.
    """
    table, day = Tally.__table__, today()
    # Always in the same order, so that two transactions never wait for each other.
    for name, amount in sorted(counts.items()):
        if amount:
            insert = insert_into(db, table).values(day=day, name=name, count=amount)
            db.execute(insert.on_conflict_do_update(
                index_elements=[table.c.day, table.c.name],
                set_={"count": table.c.count + insert.excluded.count},
            ))


def note(db: Session, name: str) -> None:
    """Counts what happened outside any transaction. A number never stops the request."""
    try:
        # What was not finished goes away first, and is never saved along with the number.
        db.rollback()
        add(db, {name: 1})
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.warning("tally_failed name=%s", name)


def too_many(
    db: Session, limit: str, detail: str, retry_after: int | None = None
) -> HTTPException:
    """Counts the limit that was reached and gives the refusal to raise."""
    note(db, f"limit:{limit}")
    headers = {"Retry-After": str(retry_after)} if retry_after is not None else None
    return HTTPException(429, detail, headers=headers)
