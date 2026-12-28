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
from app.db.models import Mail, now
from app.db.session import get_engine


def process_one():
    settings = get_settings()
    if not settings.password_recovery_configured:
        return False
    if settings.mail_transport == "resend" and not settings.resend_api_key:
        return False
    with Session(get_engine()) as db:
        row = db.scalar(
            select(Mail).order_by(Mail.created_at).with_for_update(skip_locked=True).limit(1)
        )
        if not row:
            return False
        if row.created_at < now() - 1800 or row.attempts >= 3:
            db.delete(row)
            db.commit()
            return True
        message = EmailMessage()
        message["From"], message["To"] = settings.mail_sender, row.recipient
        message["Subject"] = "Redefinir senha — Arcana"
        message.set_content(row.body)
        row.attempts += 1
        try:
            if settings.mail_transport == "resend":
                response = httpx.post(
                    "https://api.resend.com/emails",
                    headers={
                        "Authorization": "Bearer " + settings.resend_api_key.get_secret_value(),
                        "Idempotency-Key": "arcana-recovery/" + row.id,
                    },
                    json={
                        "from": settings.mail_sender, "to": [row.recipient],
                        "subject": str(message["Subject"]), "text": row.body,
                    },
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
        except (OSError, smtplib.SMTPException, httpx.HTTPError):
            logging.warning("mail_delivery_failed")
        db.commit()
        return True


if __name__ == "__main__":
    while True:
        process_one()
        time.sleep(5)
