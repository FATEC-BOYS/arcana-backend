"""The care that a reading has, for a question of who has no account yet."""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.ai.guard import GuardBlocked, check_question
from app.ai.providers.openai_provider import OpenAIProvider, ProviderFailure, ProviderUnavailable
from app.core.config import get_settings
from app.core.security import check_bucket, client_ip
from app.core.tally import note
from app.core.text import clean_text
from app.db.session import get_session
from app.modules.readings.schemas import QUESTION_MAX

router = APIRouter()
logger = logging.getLogger(__name__)
# Somebody is waiting in front of the card.
WAIT_SECONDS = 8


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=QUESTION_MAX)

    @field_validator("question")
    @classmethod
    def clean(cls, value: str) -> str:
        return clean_text(value)


class CareOut(BaseModel):
    # The same codes of a reading that was not interpreted, or nothing when all is well.
    code: str | None


def care_provider():
    """A budget of its own: visitors never use up the calls of who has a diary."""
    settings = get_settings()
    if not settings.ai_configured:
        raise HTTPException(503, "care_unavailable")
    return OpenAIProvider(
        budget="care", daily_calls=settings.daily_care_call_limit, timeout=WAIT_SECONDS
    )


@router.post("", response_model=CareOut)
def care(
    body: Question, request: Request, db: Session = Depends(get_session),
    provider=Depends(care_provider),
):
    """The question is read once and never stored."""
    check_bucket(db, "care", client_ip(request), get_settings().care_attempt_limit)
    # The model may take seconds: the connection goes back before it is asked.
    db.close()
    try:
        check_question(provider, body.question)
    except GuardBlocked as blocked:
        note(db, f"care:{blocked}")
        return {"code": str(blocked)}
    except (ProviderFailure, ProviderUnavailable) as failure:
        logger.warning("care_unavailable code=%s", failure)
        note(db, f"care:error:{failure}")
        raise HTTPException(503, "care_unavailable") from None
    return {"code": None}
