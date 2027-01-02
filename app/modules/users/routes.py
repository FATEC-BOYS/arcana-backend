from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import require_user
from app.core.usage import daily_limits, day_ends, day_of
from app.db.models import UsageBucket, User, now
from app.db.session import get_session
from app.modules.auth.routes import UserOut

router = APIRouter()


class ProfileUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=80, pattern=r".*\S.*")


@router.get("", response_model=UserOut)
def profile(user: User = Depends(require_user)):
    return user


@router.patch("", response_model=UserOut)
def update(
    body: ProfileUpdate, user: User = Depends(require_user), db: Session = Depends(get_session)
):
    user.name = body.name.strip()
    db.commit()
    return user


@router.get("/usage")
def usage(user: User = Depends(require_user), db: Session = Depends(get_session)):
    settings = get_settings()
    day = day_of(now())
    rows = {
        row.kind: row.count
        for row in db.scalars(
            select(UsageBucket).where(UsageBucket.user_id == user.id, UsageBucket.day == day)
        )
    }
    return {
        "resets_at": day_ends(day),
        "timezone": settings.report_timezone,
        "messages_per_reading": settings.max_messages_per_reading,
        "quotas": {
            kind: {
                "used": rows.get(kind, 0),
                "limit": limit,
                "remaining": max(0, limit - rows.get(kind, 0)),
            }
            for kind, limit in daily_limits().items()
        },
    }
