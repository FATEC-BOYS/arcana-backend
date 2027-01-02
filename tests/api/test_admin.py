import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db import models
from app.db.models import AdminEntry, AuthSession, Mail, SecondFactor, User, now
from app.db.session import get_engine
from app.jobs.mail_templates import render_letter
from app.modules.admin import factor as factors
from app.modules.admin.service import forget_phone

PASSWORD = "a-long-test-password"


@pytest.fixture
def owner(client, auth, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "admin_email", "A@example.com")
    monkeypatch.setattr(settings, "smtp_host", "mail.example.com")
    monkeypatch.setattr(settings, "smtp_from", "arcana@example.com")
    with Session(get_engine()) as db:
        db.scalar(select(User)).email_confirmed_at = now()
        db.commit()
    return auth


@pytest.fixture
def clock(monkeypatch):
    """Moves the time of the codes forward, in steps."""
    moved = {"steps": 0}
    monkeypatch.setattr(factors, "now", lambda: models.now() + moved["steps"] * 30)
    return moved


def code(steps=0):
    with Session(get_engine()) as db:
        return factors.code_at(db.scalar(select(SecondFactor)), factors.now() // 30 + steps)


def post(client, auth, path, **body):
    return client.post("/api/v1/admin/" + path, headers=auth, json=body)


def access(client, auth):
    return client.get("/api/v1/admin/access", headers=auth)


def tie_phone(client, auth):
    assert post(client, auth, "factor", password=PASSWORD).status_code == 200
    confirmed = post(client, auth, "factor/confirm", code=code())
    assert confirmed.status_code == 200, confirmed.text
    return confirmed.json()["codes"]


def actions():
    with Session(get_engine()) as db:
        return list(db.scalars(select(AdminEntry.action).order_by(AdminEntry.id)))


def test_codes_follow_the_standard(monkeypatch):
    # Test vectors of RFC 6238, appendix B, in the six digits that the apps show.
    monkeypatch.setattr(factors, "_seed", lambda _: b"12345678901234567890")
    for at, expected in ((59, "287082"), (1111111109, "081804"), (20000000000, "353130")):
        assert factors.code_at(None, at // 30) == expected


def test_the_place_does_not_exist_for_anyone_else(client, auth, monkeypatch):
    def refused():
        found = [access(client, auth), client.get("/api/v1/admin/orders", headers=auth)]
        found += [post(client, auth, "factor", password=PASSWORD), post(client, auth, "enter", code="000000")]
        return {response.status_code for response in found}

    assert refused() == {404}
    monkeypatch.setattr(get_settings(), "admin_email", "other@example.com")
    assert refused() == {404}
    assert client.get("/api/v1/admin/access").status_code == 401


def test_the_role_waits_for_the_confirmed_email(client, auth, monkeypatch):
    monkeypatch.setattr(get_settings(), "admin_email", "a@example.com")
    assert access(client, auth).json()["detail"] == "email_not_confirmed"
    assert post(client, auth, "factor", password=PASSWORD).status_code == 403


def test_nothing_is_seen_before_the_second_factor(client, owner, clock):
    assert access(client, owner).json()["status"] == "setup"
    assert client.get("/api/v1/admin/orders", headers=owner).json()["detail"] == "admin_closed"
    assert post(client, owner, "factor", password="not-the-password").json()["detail"] == "wrong_password"
    started = post(client, owner, "factor", password=PASSWORD).json()
    assert started["uri"].startswith("otpauth://totp/Arcana%3Aa%40example.com?secret=" + started["secret"])
    assert access(client, owner).json()["status"] == "setup"
    assert post(client, owner, "enter", code=code()).status_code == 409
    codes = post(client, owner, "factor/confirm", code=code()).json()["codes"]
    assert len(set(codes)) == factors.RECOVERY_CODES
    assert access(client, owner).json()["status"] == "open"
    assert client.get("/api/v1/admin/orders", headers=owner).json() == {"totals": [], "orders": []}
    # Another phone cannot take the place of this one.
    assert post(client, owner, "factor", password=PASSWORD).status_code == 409
    with Session(get_engine()) as db:
        kept = db.scalar(select(SecondFactor)).recovery
        assert not any(c.replace("-", "") in str(kept) for c in codes)
        assert db.scalar(select(Mail.subject)) == "Um celular foi ligado à administração do Arcana"
        mail = db.scalar(select(Mail))
        assert "Celular ligado" in render_letter(mail.letter, mail.details, "https://example.com")
    assert actions() == ["password_refused", "factor_on", "orders_seen"]


def test_each_session_needs_its_own_code_and_it_works_once(client, owner, clock):
    tie_phone(client, owner)
    login = client.post("/api/v1/auth/login", json={"email": "a@example.com", "password": PASSWORD}).json()
    other = {"Authorization": "Bearer " + login["access_token"]}
    assert access(client, other).json() == {"status": "code", "until": None, "recovery_left": 0}
    assert post(client, other, "enter", code=code()).json()["detail"] == "wrong_code"  # already used
    clock["steps"] = 1
    fresh = code()
    assert post(client, other, "enter", code=f"{fresh[:3]} {fresh[3:]}").json()["status"] == "open"
    # It stays open when the session is renewed, and closes when asked.
    renewed = client.post("/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]}).json()
    other = {"Authorization": "Bearer " + renewed["access_token"]}
    assert access(client, other).json()["status"] == "open"
    assert post(client, other, "leave").status_code == 204
    assert client.get("/api/v1/admin/orders", headers=other).status_code == 403
    assert access(client, owner).json()["status"] == "open"


def test_the_administration_closes_by_itself(client, owner, clock):
    tie_phone(client, owner)
    with Session(get_engine()) as db:
        db.scalar(select(AuthSession)).admin_until = now()
        db.commit()
    assert client.get("/api/v1/admin/orders", headers=owner).json()["detail"] == "admin_closed"


def test_a_kept_code_opens_once_and_warns(client, owner, clock):
    kept = tie_phone(client, owner)[0]
    post(client, owner, "leave")
    opened = post(client, owner, "enter", code=kept.upper())
    assert opened.json()["recovery_left"] == factors.RECOVERY_CODES - 1
    post(client, owner, "leave")
    assert post(client, owner, "enter", code=kept).status_code == 403
    assert actions()[-2:] == ["entered_with_recovery", "code_refused"]


def test_guessing_stops(client, owner, clock, monkeypatch):
    tie_phone(client, owner)
    monkeypatch.setattr(get_settings(), "auth_account_attempt_limit", 4)
    clock["steps"] = 5
    tried = [post(client, owner, "enter", code="000000").status_code for _ in range(4)]
    assert tried[-1] == 429
    # Not even the right code opens it while the limit lasts.
    assert post(client, owner, "enter", code=code()).status_code == 429


def test_a_forgotten_phone_never_opens_again(client, owner, clock):
    kept = tie_phone(client, owner)[0]
    with Session(get_engine()) as db:
        lost = db.scalar(select(SecondFactor))
        assert not forget_phone(db, "other@example.com")
        assert forget_phone(db, " A@example.com ")
        db.refresh(lost)
        db.expunge(lost)
    # Whoever was inside is out.
    assert client.get("/api/v1/admin/orders", headers=owner).json()["detail"] == "admin_closed"
    assert access(client, owner).json()["status"] == "setup"
    assert post(client, owner, "enter", code=kept).status_code == 409
    clock["steps"] = 3
    assert post(client, owner, "factor", password=PASSWORD).status_code == 200
    step = factors.now() // 30
    assert factors.code_at(lost, step) != code()
    assert post(client, owner, "factor/confirm", code=factors.code_at(lost, step)).status_code == 403
    assert post(client, owner, "factor/confirm", code=code()).status_code == 200
