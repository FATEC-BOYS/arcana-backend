from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.tally import add, too_many
from app.db.models import UsageBucket, User, now


def reserve_usage(db: Session, user_id: str, kind: str):
    # Called within the same transaction as resource/job creation. PostgreSQL serializes
    # reservations per user, so deletion or concurrent requests cannot reset quota.
    db.scalar(select(User).where(User.id == user_id).with_for_update())
    day = now() // 86400
    key = (user_id, day, kind)
    bucket = db.get(UsageBucket, key)
    settings = get_settings()
    limit = {
        "reading": settings.daily_reading_limit,
        "chart": settings.daily_chart_limit,
        "message": settings.daily_message_limit,
    }[kind]
    if bucket and bucket.count >= limit:
        raise too_many(
            db, f"daily:{kind}", f"Daily {kind} limit reached", (day + 1) * 86400 - now()
        )
    if bucket is None:
        bucket = UsageBucket(user_id=user_id, day=day, kind=kind, count=0)
        db.add(bucket)
    bucket.count += 1
    add(db, {f"use:{kind}": 1})
