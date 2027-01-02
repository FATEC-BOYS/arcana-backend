"""Who runs the house enters with the account, and then with a code from the phone."""

from fastapi import Depends, HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import auth_account_limit, passwords, require_session, require_user
from app.db.models import AdminEntry, AuthSession, Mail, Order, SecondFactor, User, now
from app.modules.admin.factor import accept, invitation, new_recovery
from app.modules.orders.service import review_view

ISSUER = "Arcana"
MAIL_LIFE = 3 * 86400
ORDERS_SHOWN = 50


def require_owner(user: User = Depends(require_user)) -> User:
    """The role is given on the server, by ADMIN_EMAIL. For anyone else the place does not exist."""
    owner = get_settings().admin_email
    if not owner or user.email != owner.strip().lower():
        raise HTTPException(404, "Not Found")
    if user.email_confirmed_at is None:
        raise HTTPException(403, "email_not_confirmed")
    return user


def _is_open(session: AuthSession) -> bool:
    return bool(session.admin_until and session.admin_until > now())


def require_admin(
    user: User = Depends(require_owner), session: AuthSession = Depends(require_session)
) -> User:
    if not _is_open(session):
        raise HTTPException(403, "admin_closed")
    return user


def record(db: Session, user: User, action: str) -> None:
    """Every entry and everything seen stays written, in the transaction of the caller."""
    db.add(AdminEntry(user_id=user.id, action=action))


def _warn(
    db: Session, user: User, letter: str, subject: str, body: str, left: int | None = None
) -> None:
    if get_settings().mail_configured:
        db.add(Mail(
            user_id=user.id, recipient=user.email, subject=subject, expires=now() + MAIL_LIFE,
            body=body + " Se não foi você, troque a senha da conta agora.",
            letter=letter, details={} if left is None else {"left": str(left)},
        ))


def _factor(db: Session, user: User) -> SecondFactor | None:
    return db.scalar(
        select(SecondFactor).where(SecondFactor.user_id == user.id).with_for_update()
    )


def access_view(db: Session, user: User, session: AuthSession) -> dict:
    factor = db.get(SecondFactor, user.id)
    if factor is None or factor.confirmed_at is None:
        return {"status": "setup", "until": None, "recovery_left": 0}
    opened = _is_open(session)
    return {
        "status": "open" if opened else "code",
        "until": session.admin_until if opened else None,
        "recovery_left": len(factor.recovery) if opened else 0,
    }


def start_factor(db: Session, user: User, password: str) -> dict:
    """The password is asked again, so that a borrowed session cannot tie another phone."""
    auth_account_limit(db, "admin", user.email)
    if not passwords.verify(password, user.password_hash):
        record(db, user, "password_refused")
        db.commit()
        raise HTTPException(403, "wrong_password")
    # Serializes two attempts, even before the row exists.
    db.scalar(select(User).where(User.id == user.id).with_for_update())
    factor = _factor(db, user)
    if factor and factor.confirmed_at:
        raise HTTPException(409, "factor_exists")
    if factor is None:
        factor = SecondFactor(user_id=user.id, turn=0, last_step=0, recovery=[])
        db.add(factor)
    factor.turn += 1
    view = invitation(factor, user.email, ISSUER)
    db.commit()
    return view


def _open(session: AuthSession) -> None:
    session.admin_until = now() + get_settings().admin_minutes * 60


def _accepted(db: Session, user: User, factor: SecondFactor, code: str) -> str:
    how = accept(factor, code)
    if how is None:
        record(db, user, "code_refused")
        db.commit()
        raise HTTPException(403, "wrong_code")
    return how


def confirm_factor(db: Session, user: User, session: AuthSession, code: str) -> list[str]:
    auth_account_limit(db, "admin", user.email)
    factor = _factor(db, user)
    if factor is None or factor.confirmed_at:
        raise HTTPException(409, "factor_exists" if factor else "factor_missing")
    _accepted(db, user, factor, code)
    factor.confirmed_at = now()
    codes = new_recovery(factor)
    _open(session)
    record(db, user, "factor_on")
    _warn(
        db, user, "admin-phone", "Um celular foi ligado à administração do Arcana",
        "A administração do Arcana agora pede o código de um aplicativo autenticador.",
    )
    db.commit()
    return codes


def enter(db: Session, user: User, session: AuthSession, code: str) -> None:
    auth_account_limit(db, "admin", user.email)
    factor = _factor(db, user)
    if factor is None or factor.confirmed_at is None:
        raise HTTPException(409, "factor_missing")
    if _accepted(db, user, factor, code) == "recovery":
        record(db, user, "entered_with_recovery")
        _warn(
            db, user, "admin-recovery", "Um código de reserva abriu a administração do Arcana",
            f"Um dos seus códigos de reserva foi usado. Restam {len(factor.recovery)}.",
            left=len(factor.recovery),
        )
    else:
        record(db, user, "entered")
    _open(session)
    db.commit()


def leave(db: Session, session: AuthSession) -> None:
    session.admin_until = None
    db.commit()


def forget_phone(db: Session, email: str) -> bool:
    """Only from the server. The row stays, so that the next phone never gets the secret of this one."""
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    factor = _factor(db, user) if user else None
    if factor is None:
        return False
    factor.confirmed_at = None
    factor.recovery = []
    # Whoever is inside with the lost phone leaves now.
    db.execute(
        update(AuthSession).where(AuthSession.user_id == user.id).values(admin_until=None)
    )
    record(db, user, "phone_forgotten")
    db.commit()
    return True


def orders_view(db: Session, user: User) -> dict:
    """What was sold. Never the picture itself: it carries the night of a person."""
    totals = db.execute(
        select(Order.status, func.count(), func.sum(Order.price_cents)).group_by(Order.status)
    )
    latest = db.scalars(select(Order).order_by(Order.number.desc()).limit(ORDERS_SHOWN))
    view = {
        "totals": [{"status": s, "count": n, "cents": cents} for s, n, cents in totals],
        "orders": [review_view(order) for order in latest],
    }
    record(db, user, "orders_seen")
    db.commit()
    return view
