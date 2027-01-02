from typing import Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import auth_rate_limit, require_session
from app.db.models import AuthSession, User
from app.db.session import get_session
from app.modules.admin.service import (
    access_view,
    confirm_factor,
    enter,
    leave,
    orders_view,
    require_admin,
    require_owner,
    start_factor,
)
from app.modules.orders.schemas import ReviewOut

router = APIRouter()
limited = [Depends(auth_rate_limit)]


class Password(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class Code(BaseModel):
    code: str = Field(min_length=6, max_length=40)


class AccessOut(BaseModel):
    status: Literal["setup", "code", "open"]
    until: int | None
    recovery_left: int


class InvitationOut(BaseModel):
    secret: str
    uri: str


class RecoveryOut(BaseModel):
    codes: list[str]


class TotalOut(BaseModel):
    status: str
    count: int
    cents: int


class OrdersOut(BaseModel):
    totals: list[TotalOut]
    orders: list[ReviewOut]


@router.get("/access", response_model=AccessOut)
def access(
    user: User = Depends(require_owner), session: AuthSession = Depends(require_session),
    db: Session = Depends(get_session),
):
    return access_view(db, user, session)


@router.post("/factor", response_model=InvitationOut, dependencies=limited)
def factor(
    body: Password, user: User = Depends(require_owner), db: Session = Depends(get_session)
):
    return start_factor(db, user, body.password)


@router.post("/factor/confirm", response_model=RecoveryOut, dependencies=limited)
def confirm(
    body: Code, user: User = Depends(require_owner),
    session: AuthSession = Depends(require_session), db: Session = Depends(get_session),
):
    return {"codes": confirm_factor(db, user, session, body.code)}


@router.post("/enter", response_model=AccessOut, dependencies=limited)
def entered(
    body: Code, user: User = Depends(require_owner),
    session: AuthSession = Depends(require_session), db: Session = Depends(get_session),
):
    enter(db, user, session, body.code)
    return access_view(db, user, session)


@router.post("/leave", status_code=204)
def left(
    _: User = Depends(require_owner), session: AuthSession = Depends(require_session),
    db: Session = Depends(get_session),
):
    leave(db, session)
    return Response(status_code=204)


@router.get("/orders", response_model=OrdersOut)
def orders(user: User = Depends(require_admin), db: Session = Depends(get_session)):
    return orders_view(db, user)
