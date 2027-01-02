"""How many readings, charts and messages an account has in each day of the house."""

from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.tally import add, too_many
from app.db.models import UsageBucket, User, now

EPOCH = date(1970, 1, 1)


def day_of(timestamp: int) -> int:
    """Days turn at the midnight of REPORT_TIMEZONE, by the clock of the server."""
    zone = ZoneInfo(get_settings().report_timezone)
    return (datetime.fromtimestamp(timestamp, UTC).astimezone(zone).date() - EPOCH).days


def day_ends(day: int) -> int:
    zone = ZoneInfo(get_settings().report_timezone)
    return int(datetime.combine(EPOCH + timedelta(days=day + 1), time(), zone).timestamp())


def daily_limits() -> dict[str, int]:
    settings = get_settings()
    return {
        "reading": settings.daily_reading_limit,
        "chart": settings.daily_chart_limit,
        "message": settings.daily_message_limit,
    }


def reserve_usage(db: Session, user_id: str, kind: str):
    # Called within the same transaction as resource/job creation. PostgreSQL serializes
    # reservations per user, so deletion or concurrent requests cannot reset quota.
    db.scalar(select(User).where(User.id == user_id).with_for_update())
    day = day_of(now())
    # Locked and read again: the worker may be giving one back right now.
    bucket = db.get(
        UsageBucket, (user_id, day, kind), with_for_update=True, populate_existing=True
    )
    if bucket and bucket.count >= daily_limits()[kind]:
        raise too_many(
            db, f"daily:{kind}", f"Daily {kind} limit reached", day_ends(day) - now()
        )
    if bucket is None:
        bucket = UsageBucket(user_id=user_id, day=day, kind=kind, count=0)
        db.add(bucket)
    bucket.count += 1
    add(db, {f"use:{kind}": 1})


def give_back(db: Session, user_id: str, kind: str, reserved_at: int) -> None:
    """What the house could not deliver is not spent. It returns to the day it was taken from."""
    db.execute(
        update(UsageBucket)
        .where(
            UsageBucket.user_id == user_id, UsageBucket.kind == kind,
            UsageBucket.day == day_of(reserved_at), UsageBucket.count > 0,
        )
        .values(count=UsageBucket.count - 1)
    )
    add(db, {f"back:{kind}": 1})
