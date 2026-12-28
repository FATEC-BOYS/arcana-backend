import pytest
from sqlalchemy.orm import Session
from starlette.requests import Request

from app.ai.providers.openai_provider import OpenAIProvider, ProviderUnavailable
from app.core.config import get_settings
from app.core.rate_limit import private_key, take
from app.core.security import client_ip
from app.db.models import now
from app.db.session import get_engine


def test_independent_auth_buckets(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "auth_attempt_limit", 2)
    monkeypatch.setattr(settings, "auth_account_attempt_limit", 100)
    body = {"email": "audit@example.com", "password": "a-long-test-password"}
    assert client.post("/api/v1/auth/login", json=body).status_code == 401
    assert client.post("/api/v1/auth/login", json=body).status_code == 401
    assert client.post("/api/v1/auth/login", json=body).status_code == 429
    assert client.post(
        "/api/v1/auth/register", json={**body, "name": "Audit"}
    ).status_code == 201
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": "x" * 32}).status_code == 401


def test_account_bucket_case_insensitive(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "auth_account_attempt_limit", 1)
    body = {"email": "AUDIT@example.com", "password": "a-long-test-password"}
    assert client.post("/api/v1/auth/login", json=body).status_code == 401
    body["email"] = body["email"].lower()
    assert client.post("/api/v1/auth/login", json=body).status_code == 429
    body["email"] = "other@example.com"
    assert client.post("/api/v1/auth/login", json=body).status_code == 401


def test_atomic_counter_rejects_and_resets(client, monkeypatch):
    import app.core.rate_limit as rate_limit

    timestamp = now()
    key = private_key("test", "counter")
    with Session(get_engine()) as db:
        assert take(db, key, 2, timestamp + 60)
        assert take(db, key, 2, timestamp + 60)
        assert not take(db, key, 2, timestamp + 60)
        monkeypatch.setattr(rate_limit, "now", lambda: timestamp + 60)
        assert take(db, key, 2, timestamp + 120)


def test_proxy_header_trusted_only_from_explicit_network(client, monkeypatch):
    def request(peer, headers):
        return Request({"type": "http", "client": (peer, 1234), "headers": headers})

    header = [(b"x-real-ip", b"203.0.113.25")]
    assert client_ip(request("192.0.2.10", header)) == "192.0.2.10"
    monkeypatch.setattr(get_settings(), "trusted_proxy_cidrs", ["192.0.2.0/24"])
    assert client_ip(request("192.0.2.10", header)) == "203.0.113.25"
    assert client_ip(request("198.51.100.5", header)) == "198.51.100.5"
    assert client_ip(request("192.0.2.10", header * 2)) == "192.0.2.10"


def test_global_provider_budget(client, monkeypatch):
    from unittest.mock import Mock

    monkeypatch.setattr(get_settings(), "daily_provider_call_limit", 1)
    a = OpenAIProvider(client=Mock())
    b = OpenAIProvider(client=Mock())
    a.enforce_budget = b.enforce_budget = True
    a._reserve_call()
    with pytest.raises(ProviderUnavailable, match="provider_daily_budget_exhausted"):
        b._reserve_call()
    assert b.calls == 0


def test_release_gate_never_calls_provider(client, auth, monkeypatch):
    from unittest.mock import Mock

    from pydantic import SecretStr

    from app.jobs.worker import process_one
    from tests.support import create_reading

    reading = create_reading(client, auth)
    settings = get_settings()
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "openai_api_key", SecretStr("synthetic"))
    monkeypatch.setattr(settings, "ai_release_approved", False)
    factory = Mock()
    assert process_one(factory)
    factory.assert_not_called()
    result = client.get("/api/v1/readings/" + reading["id"], headers=auth).json()
    assert result["error_code"] == "ai_release_not_approved"
    assert not settings.ai_configured


def test_cleanup_does_not_remove_active_counters(client):
    from app.core.rate_limit import cleanup_expired

    with Session(get_engine()) as db:
        expired = private_key("test", "expired")
        active = private_key("test", "active")
        assert take(db, expired, 1, now() - 1)
        assert take(db, active, 1, now() + 60)
        cleanup_expired(db)
        assert take(db, expired, 1, now() + 60)
        assert not take(db, active, 1, now() + 60)
