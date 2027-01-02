import secrets

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.schemas import TokenOut
from app.core.captcha import verify_captcha
from app.core.config import get_settings
from app.core.security import (
    DUMMY_HASH,
    auth_account_limit,
    auth_rate_limit,
    bearer,
    digest,
    issue_session,
    passwords,
    require_user,
)
from app.db.models import AuthSession, Mail, ResetToken, User, now
from app.db.session import get_session

router = APIRouter(dependencies=[Depends(auth_rate_limit)])


class CaptchaBody(BaseModel):
    captcha_token: str | None = Field(default=None, max_length=2048)


class Login(CaptchaBody):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


class Register(Login):
    name: str = Field(min_length=1, max_length=80)


class Refresh(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=256)


class Logout(BaseModel):
    everywhere: bool = True


class Forgot(CaptchaBody):
    email: EmailStr


class Reset(BaseModel):
    token: str = Field(min_length=20, max_length=256)
    password: str = Field(min_length=10, max_length=128)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    name: str


@router.post("/register", status_code=201, response_model=TokenOut)
def register(body: Register, db: Session = Depends(get_session)):
    verify_captcha(body.captcha_token, "register")
    auth_account_limit(db, "register", str(body.email))
    user = User(
        email=str(body.email).lower(),
        name=body.name.strip() or "Arcana",
        password_hash=passwords.hash(body.password),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Unable to register this email") from None
    return issue_session(db, user.id)


@router.post("/login", response_model=TokenOut)
def login(body: Login, db: Session = Depends(get_session)):
    verify_captcha(body.captcha_token, "login")
    auth_account_limit(db, "login", str(body.email))
    user = db.scalar(select(User).where(User.email == str(body.email).lower()))
    if not passwords.verify(body.password, user.password_hash if user else DUMMY_HASH) or not user:
        raise HTTPException(401, "Invalid credentials")
    return issue_session(db, user.id)


@router.post("/refresh", response_model=TokenOut)
def refresh(body: Refresh, db: Session = Depends(get_session)):
    row = db.scalar(
        select(AuthSession)
        .where(
            AuthSession.refresh_hash == digest(body.refresh_token),
            AuthSession.refresh_expires > now(),
        )
        .with_for_update()
    )
    if row is None:
        raise HTTPException(401, "Invalid refresh token")
    return issue_session(db, row.user_id, row)


@router.post("/logout", status_code=204)
def logout(
    body: Logout | None = None,
    user: User = Depends(require_user),
    credentials: HTTPAuthorizationCredentials = Depends(bearer),
    db: Session = Depends(get_session),
):
    # Without a choice every session ends, immediately and across devices.
    sessions = delete(AuthSession).where(AuthSession.user_id == user.id)
    if body and not body.everywhere:
        sessions = sessions.where(AuthSession.access_hash == digest(credentials.credentials))
    db.execute(sessions)
    db.commit()
    return Response(status_code=204)


@router.post("/forgot-password", status_code=202)
def forgot(body: Forgot, db: Session = Depends(get_session)):
    verify_captcha(body.captcha_token, "forgot")
    auth_account_limit(db, "forgot", str(body.email))
    settings = get_settings()
    if not settings.password_recovery_configured:
        raise HTTPException(503, "Password recovery email is not configured")
    user = db.scalar(select(User).where(User.email == str(body.email).lower()))
    if user:
        token = secrets.token_urlsafe(48)
        db.execute(delete(Mail).where(Mail.user_id == user.id))
        db.execute(delete(ResetToken).where(ResetToken.user_id == user.id))
        db.add(ResetToken(user_id=user.id, token_hash=digest(token), expires=now() + 1800))
        # Fragment keeps the token out of server access logs. The frontend must consume it.
        link = settings.public_frontend_url.rstrip("/") + "/redefinir-senha#token=" + token
        db.add(
            Mail(
                user_id=user.id,
                recipient=user.email,
                subject="Redefinir senha — Arcana",
                expires=now() + 1800,
                body="Redefina sua senha Arcana (válido por 30 minutos): " + link,
            )
        )
        db.commit()
    return {"detail": "If the account exists, recovery instructions will be sent"}


@router.post("/reset-password", status_code=204)
def reset(body: Reset, db: Session = Depends(get_session)):
    row = db.scalar(
        select(ResetToken)
        .where(ResetToken.token_hash == digest(body.token), ResetToken.expires > now())
        .with_for_update()
    )
    if not row:
        raise HTTPException(400, "Invalid or expired token")
    user = db.get(User, row.user_id)
    user.password_hash = passwords.hash(body.password)
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    db.execute(delete(ResetToken).where(ResetToken.user_id == user.id))
    db.execute(delete(Mail).where(Mail.user_id == user.id))
    db.commit()
    return Response(status_code=204)


class DeleteAccount(BaseModel):
    password: str = Field(min_length=1, max_length=256)


@router.post("/delete-account", status_code=204)
def delete_account(
    body: DeleteAccount,
    user: User = Depends(require_user),
    db: Session = Depends(get_session),
):
    """LGPD: the person may erase the account and everything that hangs from it.

    The password is asked again so that a borrowed session cannot erase a life.
    Rows that belong to the user cascade from users.id; orders keep no account,
    so they are not touched here and follow the order retention of their own.
    """
    auth_account_limit(db, "delete-account", user.email)
    if not passwords.verify(body.password, user.password_hash):
        raise HTTPException(401, "Invalid credentials")
    db.execute(delete(User).where(User.id == user.id))
    db.commit()
    return Response(status_code=204)
