"""Outbox worker; SMTP or HTTPS delivery only when configured."""

import logging
import smtplib
import ssl
import time
from email.message import EmailMessage

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.tally import add
from app.db.models import Mail, now
from app.db.session import get_engine
from app.jobs.mail_templates import render_transactional_html

RETRY_SECONDS, MAX_RETRY_SECONDS = 30, 3600


def process_one():
    settings = get_settings()
    if not settings.mail_configured:
        return False
    if settings.mail_transport == "resend" and not settings.resend_api_key:
        return False
    with Session(get_engine()) as db:
        row = db.scalar(
            select(Mail).where(Mail.due <= now()).order_by(Mail.created_at)
            .with_for_update(skip_locked=True).limit(1)
        )
        if not row:
            return False
        if row.expires <= now():
            db.delete(row)
            add(db, {"mail:expired": 1})
            db.commit()
            return True
        message = EmailMessage()
        message["From"], message["To"] = settings.mail_sender, row.recipient
        message["Subject"] = row.subject
        if row.reply_to:
            message["Reply-To"] = row.reply_to
        message.set_content(row.body)
        html = render_transactional_html(row.subject, row.body, settings.public_frontend_url)
        if html is not None:
            message.add_alternative(html, subtype="html")
        row.attempts += 1
        # Waits longer after each failure, and never holds the mail behind it.
        row.due = now() + min(RETRY_SECONDS * 4 ** (row.attempts - 1), MAX_RETRY_SECONDS)
        try:
            if settings.mail_transport == "resend":
                headers = {
                    "Authorization": "Bearer " + settings.resend_api_key.get_secret_value(),
                    "Idempotency-Key": "arcana-mail/" + row.id,
                }
                payload = {
                    "from": settings.mail_sender, "to": [row.recipient],
                    "subject": str(message["Subject"]), "text": row.body,
                    **({"reply_to": row.reply_to} if row.reply_to else {}),
                }
                response = httpx.post(
                    "https://api.resend.com/emails",
                    headers=headers,
                    json={**payload, **({"html": html} if html is not None else {})},
                    timeout=15,
                )
                # A message already accepted by the pre-HTML worker may be retried
                # during rollout. Resend rejects a changed payload for the same key.
                # Recover the original response by retrying the old payload, NEVER
                # by changing the key or assuming delivery from a 409.
                if html is not None and response.status_code == 409:
                    try:
                        legacy_conflict = response.json().get("name") == "invalid_idempotent_request"
                    except (ValueError, AttributeError):
                        legacy_conflict = False
                    if legacy_conflict:
                        response = httpx.post(
                            "https://api.resend.com/emails",
                            headers=headers,
                            json=payload,
                            timeout=15,
                        )
                response.raise_for_status()
            else:
                with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
                    smtp.starttls(context=ssl.create_default_context())
                    if settings.smtp_username and settings.smtp_password:
                        smtp.login(settings.smtp_username, settings.smtp_password.get_secret_value())
                    smtp.send_message(message)
            db.delete(row)
            outcome = "mail:sent"
        except (OSError, smtplib.SMTPException, httpx.HTTPError):
            logging.warning("mail_delivery_failed")
            outcome = "mail:failed"
        add(db, {outcome: 1})
        db.commit()
        return True


if __name__ == "__main__":
    while True:
        process_one()
        time.sleep(5)
