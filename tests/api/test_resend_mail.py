import httpx
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Mail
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
        expected_key = "arcana-recovery/" + row.id

    def send(url, **kwargs):
        assert url == "https://api.resend.com/emails"
        assert kwargs["headers"]["Idempotency-Key"] == expected_key
        assert kwargs["headers"]["Authorization"] == "Bearer synthetic-key"
        assert kwargs["json"]["to"] == ["a@example.com"]
        assert "redefinir-senha#token=" in kwargs["json"]["text"]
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
