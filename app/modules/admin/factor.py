"""The codes of an authenticator app (RFC 6238), and the ones to keep for when the phone is lost."""

import hmac
import secrets
from base64 import b32encode
from hashlib import sha1
from urllib.parse import quote, urlencode

from app.core.rate_limit import private_key
from app.db.models import SecondFactor, now

STEP_SECONDS, DIGITS = 30, 6
# Steps before and after this one that still count: the clock of a phone is never exact.
DRIFT = 1
RECOVERY_CODES = 8


def _seed(factor: SecondFactor) -> bytes:
    """Made from the secret of the server: a leaked database does not open the second door."""
    return bytes.fromhex(private_key("admin:factor", f"{factor.user_id}\0{factor.turn}"))[:20]


def code_at(factor: SecondFactor, step: int) -> str:
    mac = hmac.digest(_seed(factor), step.to_bytes(8, "big"), sha1)
    start = mac[-1] & 15
    number = int.from_bytes(mac[start : start + 4], "big") & 0x7FFFFFFF
    return str(number % 10**DIGITS).zfill(DIGITS)


def _accept_step(factor: SecondFactor, code: str) -> bool:
    current = now() // STEP_SECONDS
    for step in range(current - DRIFT, current + DRIFT + 1):
        # A code that was already used, or is older than it, never works again.
        if step > factor.last_step and hmac.compare_digest(code_at(factor, step), code):
            factor.last_step = step
            return True
    return False


def _recovery_key(factor: SecondFactor, code: str) -> str:
    return private_key("admin:recovery", f"{factor.user_id}\0{code}")


def accept(factor: SecondFactor, typed: str) -> str | None:
    """How the code was accepted, if it was: from the app, or one of the kept ones, used up now."""
    code = "".join(c for c in typed.lower() if c.isascii() and c.isalnum())
    if len(code) == DIGITS and code.isdecimal():
        return "app" if _accept_step(factor, code) else None
    key = _recovery_key(factor, code)
    if key not in factor.recovery:
        return None
    factor.recovery = [kept for kept in factor.recovery if kept != key]
    return "recovery"


def new_recovery(factor: SecondFactor) -> list[str]:
    """Shown once. The database only keeps what is needed to recognize them."""
    codes = [secrets.token_hex(6) for _ in range(RECOVERY_CODES)]
    factor.recovery = [_recovery_key(factor, code) for code in codes]
    return ["-".join((code[:4], code[4:8], code[8:])) for code in codes]


def invitation(factor: SecondFactor, email: str, issuer: str) -> dict:
    """What the authenticator app needs, to be read as a picture or typed."""
    secret = b32encode(_seed(factor)).decode()
    query = urlencode({"secret": secret, "issuer": issuer}, quote_via=quote)
    return {"secret": secret, "uri": f"otpauth://totp/{quote(f'{issuer}:{email}')}?{query}"}
