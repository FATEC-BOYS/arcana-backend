import httpx
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Mail, now
from app.db.session import get_engine
from app.jobs.mail_worker import process_one


def test_resend_worker_delivers_and_deletes_outbox(client, auth, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "mail_transport", "resend")
    monkeypatch.setattr(settings, "mail_from", "Arcana <noreply@example.com>")
    monkeypatch.setattr(settings, "resend_api_key", SecretStr("synthetic-key"))
    monkeypatch.setattr(settings, "resend_delivery_ready", True)
    assert client.post(
        "/api/v1/auth/forgot-password", json={"email": "a@example.com"}
    ).status_code == 202
    with Session(get_engine()) as db:
        row = db.scalar(select(Mail))
        expected_key = "arcana-mail/" + row.id

    def send(url, **kwargs):
        assert url == "https://api.resend.com/emails"
        assert kwargs["headers"]["Idempotency-Key"] == expected_key
        assert kwargs["headers"]["Authorization"] == "Bearer synthetic-key"
        assert kwargs["json"]["to"] == ["a@example.com"]
        assert "redefinir-senha#token=" in kwargs["json"]["text"]
        link = kwargs["json"]["text"].split()[-1]
        assert f'href="{link}"' in kwargs["json"]["html"]
        assert "Redefinir minha senha" in kwargs["json"]["html"]
        return httpx.Response(200, request=httpx.Request("POST", url), json={"id": "test"})

    monkeypatch.setattr("app.jobs.mail_worker.httpx.post", send)
    assert process_one()
    with Session(get_engine()) as db:
        assert db.scalar(select(Mail)) is None


def test_resend_worker_without_key_does_not_consume_outbox(client, auth, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "mail_transport", "resend")
    monkeypatch.setattr(settings, "mail_from", "Arcana <noreply@example.com>")
    monkeypatch.setattr(settings, "resend_delivery_ready", True)
    assert client.post(
        "/api/v1/auth/forgot-password", json={"email": "a@example.com"}
    ).status_code == 202
    assert not process_one()
    with Session(get_engine()) as db:
        assert db.scalar(select(Mail)).attempts == 0


def test_message_from_before_the_letters_goes_as_text(client, monkeypatch):
    """The same payload as before, so that Resend recognizes a repeated delivery."""
    settings = get_settings()
    monkeypatch.setattr(settings, "mail_transport", "resend")
    monkeypatch.setattr(settings, "mail_from", "Arcana <noreply@example.com>")
    monkeypatch.setattr(settings, "resend_api_key", SecretStr("synthetic-key"))
    monkeypatch.setattr(settings, "resend_delivery_ready", True)
    with Session(get_engine()) as db:
        db.add(Mail(recipient="a@example.com", subject="s", body="b", expires=now() + 60))
        db.commit()
    sent = []

    def send(url, **kwargs):
        sent.append(kwargs["json"])
        return httpx.Response(200, request=httpx.Request("POST", url), json={"id": "test"})

    monkeypatch.setattr("app.jobs.mail_worker.httpx.post", send)
    assert process_one()
    assert set(sent[0]) == {"from", "to", "subject", "text"}


def test_smtp_multipart_preserves_original_text(client, auth, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "mail_transport", "smtp")
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_from", "Arcana <noreply@example.com>")
    assert client.post(
        "/api/v1/auth/forgot-password", json={"email": "a@example.com"}
    ).status_code == 202
    with Session(get_engine()) as db:
        original = db.scalar(select(Mail)).body
    captured = []

    class FakeSMTP:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self, **kwargs):
            pass

        def send_message(self, message):
            captured.append(message)

    monkeypatch.setattr("app.jobs.mail_worker.smtplib.SMTP", FakeSMTP)
    assert process_one()
    assert len(captured) == 1
    message = captured[0]
    assert message.get_content_type() == "multipart/alternative"
    assert message.get_body(("plain",)).get_content().rstrip("\n") == original.rstrip("\n")
    assert original.split()[-1] in message.get_body(("html",)).get_content()
