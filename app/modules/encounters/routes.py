from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from pydantic import AfterValidator
from sqlalchemy.orm import Session

from app.api.schemas import ReadingOut
from app.core.security import client_ip, require_user
from app.db.models import User
from app.db.session import get_session
from app.modules.encounters.schemas import (
    EncounterOut,
    EncountersOut,
    Turn,
    Visit,
    VisitorCardOut,
    Words,
    valid_timezone,
)
from app.modules.encounters.service import (
    create_portrait,
    encounter_view,
    state_view,
    turn_card,
    visitor_card,
    write_words,
)
from app.modules.readings.service import reading_view

router = APIRouter()
Timezone = Annotated[str, Query(min_length=1, max_length=64), AfterValidator(valid_timezone)]


@router.get("", response_model=EncountersOut)
def encounters(
    timezone: Timezone, user: User = Depends(require_user), db: Session = Depends(get_session)
):
    return state_view(db, user, timezone)


@router.post("", response_model=EncountersOut)
def turn(body: Turn, user: User = Depends(require_user), db: Session = Depends(get_session)):
    turn_card(db, user, body.timezone, body.claim)
    return state_view(db, user, body.timezone)


@router.post("/visitor", response_model=VisitorCardOut)
def visitor(body: Visit, request: Request, db: Session = Depends(get_session)):
    return visitor_card(db, client_ip(request), body.timezone, body.claim)


@router.post("/portrait", status_code=202, response_model=ReadingOut)
def portrait(user: User = Depends(require_user), db: Session = Depends(get_session)):
    return reading_view(create_portrait(db, user))


@router.put("/{card_id}", response_model=EncounterOut)
def words(
    card_id: str,
    body: Words,
    user: User = Depends(require_user),
    db: Session = Depends(get_session),
):
    return encounter_view(write_words(db, user, card_id, body.words))
