import hashlib
import secrets
from ipaddress import ip_address, ip_network

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import private_key, take
from app.core.tally import too_many
from app.db.models import AuthSession, User, now
from app.db.session import get_session

passwords = PasswordHash.recommended()
DUMMY_HASH = passwords.hash("dummy-password-for-timing-only")
bearer = HTTPBearer(auto_error=False)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_session(db: Session, user_id: str, existing: AuthSession | None = None):
    access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    row = existing or AuthSession(user_id=user_id)
    row.access_hash, row.refresh_hash = digest(access), digest(refresh)
    row.access_expires, row.refresh_expires = now() + 900, now() + 30 * 86400
    db.add(row)
    db.commit()
    return {
        "access_token": access,
        "refresh_token": refresh,
        "token_type": "bearer",
        "expires_in": 900,
    }


def require_session(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_session),
) -> AuthSession:
    if credentials is None:
        raise HTTPException(401, "Authentication required", headers={"WWW-Authenticate": "Bearer"})
    row = db.scalar(
        select(AuthSession).where(
            AuthSession.access_hash == digest(credentials.credentials),
            AuthSession.access_expires > now(),
        )
    )
    if row is None:
        raise HTTPException(401, "Session expired", headers={"WWW-Authenticate": "Bearer"})
    return row


def require_user(
    row: AuthSession = Depends(require_session), db: Session = Depends(get_session)
) -> User:
    user = db.get(User, row.user_id)
    if user is None:
        raise HTTPException(401, "Session expired", headers={"WWW-Authenticate": "Bearer"})
    return user


def client_ip(request: Request) -> str:
    """Use one validated proxy-provided IP only for explicitly trusted peers."""
    peer = request.client.host if request.client else "unknown"
    try:
        address = ip_address(peer)
        trusted = any(
            address in ip_network(cidr) for cidr in get_settings().trusted_proxy_cidrs
        )
        values = request.headers.getlist("x-real-ip")
        if trusted and len(values) == 1:
            return str(ip_address(values[0]))
        return str(address)
    except ValueError:
        return peer


def check_bucket(db: Session, namespace: str, subject: str, limit: int) -> None:
    window = get_settings().auth_window_seconds
    if not take(db, private_key(namespace, subject), limit, now() + window):
        raise too_many(db, namespace, "Too many attempts", window)


def auth_rate_limit(request: Request, db: Session = Depends(get_session)):
    settings = get_settings()
    scope = request.url.path.rsplit("/", 1)[-1]
    limit = (
        settings.auth_session_attempt_limit
        if scope in {"refresh", "logout"} else settings.auth_attempt_limit
    )
    check_bucket(db, f"auth:peer:{scope}", client_ip(request), limit)


def auth_account_limit(db: Session, scope: str, email: str) -> None:
    # Called after CAPTCHA, so anonymous requests without a verified challenge
    # cannot exhaust someone else's account bucket.
    check_bucket(db, f"auth:account:{scope}", email.strip().lower(),
                  get_settings().auth_account_attempt_limit)
