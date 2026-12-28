import httpx
import pytest
from pydantic import SecretStr

from app.core.config import get_settings

REGISTER = {"email": "robot@example.com", "name": "Test", "password": "long-test-password"}


@pytest.fixture
def captcha(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "captcha_enabled", True)
    monkeypatch.setattr(settings, "turnstile_secret_key", SecretStr("test-secret"))
    monkeypatch.setattr(settings, "turnstile_hostnames", ["arcana.example.com"])
    return client


def mock_verification(monkeypatch, response):
    def post(*args, **kwargs):
        assert kwargs["data"]["secret"] == "test-secret"
        assert kwargs["data"]["response"] == "test-token"
        return httpx.Response(200, request=httpx.Request("POST", args[0]), json=response)
    monkeypatch.setattr("app.core.captcha.httpx.post", post)


@pytest.mark.parametrize("route,body", [
    ("register", REGISTER),
    ("login", {"email": REGISTER["email"], "password": REGISTER["password"]}),
    ("forgot-password", {"email": REGISTER["email"]}),
])
def test_missing_captcha_is_rejected(captcha, route, body):
    result = captcha.post(f"/api/v1/auth/{route}", json=body)
    assert result.status_code == 400
    assert result.json()["detail"] == "captcha_required"


@pytest.mark.parametrize("verdict", [
    {"success": False},
    {"success": True, "hostname": "wrong.example.com", "action": "register"},
    {"success": True, "hostname": "arcana.example.com", "action": "login"},
])
def test_rejects_invalid_challenge(captcha, monkeypatch, verdict):
    mock_verification(monkeypatch, verdict)
    result = captcha.post("/api/v1/auth/register", json={**REGISTER, "captcha_token": "test-token"})
    assert result.status_code == 400
    assert result.json()["detail"] == "captcha_invalid"


def test_accepts_valid_challenge(captcha, monkeypatch):
    mock_verification(monkeypatch, {
        "success": True, "hostname": "arcana.example.com", "action": "register",
    })
    result = captcha.post("/api/v1/auth/register", json={**REGISTER, "captcha_token": "test-token"})
    assert result.status_code == 201


def test_outage_blocks_registration(captcha, monkeypatch):
    def unavailable(*args, **kwargs):
        raise httpx.ConnectError("timeout")
    monkeypatch.setattr("app.core.captcha.httpx.post", unavailable)
    result = captcha.post("/api/v1/auth/register", json={**REGISTER, "captcha_token": "test-token"})
    assert result.status_code == 503
    assert result.json()["detail"] == "captcha_unavailable"
