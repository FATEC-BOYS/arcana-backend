"""Server-side Turnstile validation; never log or retain challenge tokens."""
import httpx
from fastapi import HTTPException

from app.core.config import get_settings

SITEVERIFY = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def verify_captcha(token: str | None, action: str) -> None:
    settings = get_settings()
    if not settings.captcha_enabled:
        return
    if not token or not token.strip() or len(token) > 2048:
        raise HTTPException(400, "captcha_required")
    try:
        response = httpx.post(
            SITEVERIFY,
            data={"secret": settings.turnstile_secret_key.get_secret_value(), "response": token},
            timeout=5.0,
        )
        response.raise_for_status()
        result = response.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, "captcha_unavailable") from None
    if not isinstance(result, dict):
        raise HTTPException(503, "captcha_unavailable")
    if (
        result.get("success") is not True
        or result.get("hostname") not in settings.turnstile_hostnames
        or result.get("action") != action
    ):
        raise HTTPException(400, "captcha_invalid")
