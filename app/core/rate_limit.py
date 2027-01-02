"""Atomic fixed-window counters for all replicas, without retaining identifiers."""

from hashlib import sha256
from hmac import new

from sqlalchemy import case, delete, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import RateBucket, now


def private_key(namespace: str, subject: str) -> str:
    secret = get_settings().rate_limit_secret.get_secret_value().encode()
    return new(secret, f"{namespace}\0{subject}".encode(), sha256).hexdigest()


def insert_into(db: Session, table):
    """An insert that can also update, in the dialect of this database."""
    return (pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert)(table)


def take(db: Session, key: str, limit: int, expires: int) -> bool:
    """Reserve one slot, atomically even when the row does not exist yet."""
    timestamp = now()
    row = RateBucket.__table__
    stmt = insert_into(db, row).values(key=key, count=1, expires=expires)
    stmt = stmt.on_conflict_do_update(
        index_elements=[row.c.key],
        set_={
            "count": case((row.c.expires <= timestamp, 1), else_=row.c.count + 1),
            "expires": case((row.c.expires <= timestamp, expires), else_=row.c.expires),
        },
        where=or_(row.c.expires <= timestamp, row.c.count < limit),
    ).returning(row.c.count)
    accepted = db.scalar(stmt) is not None
    db.commit()
    return accepted


def cleanup_expired(db: Session, batch_size: int = 1000) -> None:
    """Bound housekeeping work and leave active counters untouched."""
    expired = select(RateBucket.key).where(RateBucket.expires <= now()).limit(batch_size)
    db.execute(delete(RateBucket).where(RateBucket.key.in_(expired), RateBucket.expires <= now()))
    db.commit()
