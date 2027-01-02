from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core import tally
from app.core.config import get_settings
from app.db.models import Mail, Tally, User, now
from app.db.session import get_engine
from app.jobs import mail_worker, worker
from tests.api.test_sky import RECIPE
from tests.support import FakeProvider, create_reading


def counted() -> dict[str, int]:
    with Session(get_engine()) as db:
        return {row.name: row.count for row in db.scalars(select(Tally))}


def test_numbers_survive_the_account_and_never_name_anyone(client, auth):
    reading_id = create_reading(client, auth)["id"]
    assert worker.process_one(FakeProvider)
    model = FakeProvider.model
    before = counted()
    assert before["new:user"] == before["use:reading"] == 1
    assert before[f"ai:calls:{model}"] > 0
    assert not any(name.startswith("ai:error") for name in before)
    gone = client.post(
        "/api/v1/auth/delete-account", headers=auth, json={"password": "a-long-test-password"}
    )
    assert gone.status_code == 204, gone.text
    after = counted()
    assert after == before
    with Session(get_engine()) as db:
        assert db.scalar(select(User)) is None
    assert not any(secret in name for name in after for secret in (reading_id, "a@example.com"))


def test_counts_each_refusal_by_its_limit(client, auth, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "daily_reading_limit", 1)
    create_reading(client, auth)
    for key in ("second-reading-1", "third-reading-1"):
        refused = client.post(
            "/api/v1/readings", headers={**auth, "Idempotency-Key": key},
            json={"question": "Como refletir sobre meu trabalho?"},
        )
        assert refused.status_code == 429
        assert int(refused.headers["Retry-After"]) > 0
    monkeypatch.setattr(settings, "visit_attempt_limit", 1)
    assert [client.post("/api/v1/visits").status_code for _ in range(3)] == [204, 429, 429]
    numbers = counted()
    # What was refused is not use.
    assert numbers["use:reading"] == 1
    assert numbers["limit:daily:reading"] == 2
    assert numbers["visit"] == 1
    assert numbers["limit:visit"] == 2


def test_an_account_that_was_not_made_is_not_counted(client, auth):
    again = client.post(
        "/api/v1/auth/register",
        json={"email": "a@example.com", "name": "Ale", "password": "a-long-test-password"},
    )
    assert again.status_code == 409
    assert counted()["new:user"] == 1


def test_counts_the_press(client, monkeypatch):
    assert client.post("/api/v1/sky/preview", json=RECIPE).status_code == 200
    monkeypatch.setattr(get_settings(), "press_node", "no-such-program")
    assert client.post("/api/v1/sky/preview", json=RECIPE).status_code == 503
    assert counted() == {"preview:sky": 1, "press:failed": 1}


def test_counts_the_mail_that_left_and_the_one_that_did_not(client, monkeypatch):
    settings = get_settings()
    for name, value in {
        "mail_transport": "resend", "mail_from": "Arcana <noreply@example.com>",
        "resend_api_key": SecretStr("synthetic-key"), "resend_delivery_ready": True,
    }.items():
        monkeypatch.setattr(settings, name, value)
    with Session(get_engine()) as db:
        for expires in (now() + 900, now() - 1):
            db.add(Mail(recipient="a@example.com", subject="s", body="b", expires=expires))
        db.commit()

    def broken(*_, **__):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(mail_worker.httpx, "post", broken)
    while mail_worker.process_one():
        pass
    with Session(get_engine()) as db:
        db.scalar(select(Mail)).due = 0
        db.commit()
    monkeypatch.setattr(
        mail_worker.httpx, "post",
        lambda *_, **__: SimpleNamespace(raise_for_status=lambda: None),
    )
    assert mail_worker.process_one()
    assert counted() == {"mail:expired": 1, "mail:failed": 1, "mail:sent": 1}


def test_the_day_starts_where_the_house_is(monkeypatch):
    late = datetime(2027, 1, 3, 1, 30, tzinfo=UTC)
    monkeypatch.setattr(tally, "now", lambda: int(late.timestamp()))
    assert tally.today() == "2027-01-02"


def test_a_number_never_stops_the_request(client, monkeypatch, caplog):
    def unavailable(*_):
        raise OperationalError("insert", {}, Exception("locked"))

    monkeypatch.setattr(tally, "add", unavailable)
    assert client.post("/api/v1/visits").status_code == 204
    assert "tally_failed name=visit" in caplog.text
