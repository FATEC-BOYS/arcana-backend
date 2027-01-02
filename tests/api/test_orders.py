import re

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Mail, Order, now
from app.db.session import get_engine
from app.jobs.mail_worker import process_one
from app.modules.orders.pix import crc16, pix_code
from app.modules.orders.service import forget_abandoned

RECIPE = {
    "model": "watch", "palette": "wine", "date": "2019-07-13", "time": "20:30", "second": False,
    "place": {"label": "Santo André, SP", "latitude": -23.66, "longitude": -46.53,
              "timezone": "America/Sao_Paulo"},
    "title": "O céu do nosso sim", "names": "Marina e Tomás",
}
ORDER = {"email": "Marina@example.com", "recipe": RECIPE}


@pytest.fixture
def shop(client, monkeypatch):
    settings = get_settings()
    for name, value in {
        "mail_transport": "resend", "mail_from": "Arcana <noreply@example.com>",
        "resend_api_key": SecretStr("synthetic-key"), "resend_delivery_ready": True,
        "pix_key": "123e4567-e12b-12d1-a456-426655440000", "pix_name": "Estúdio de Teste",
        "pix_city": "São Paulo", "order_price_cents": 1490, "seller_email": "seller@example.com",
    }.items():
        monkeypatch.setattr(settings, name, value)
    return client


def mails():
    with Session(get_engine()) as db:
        return [(m.recipient, m.subject, m.body) for m in db.scalars(select(Mail))]


def ticket(body):
    order_id, key = re.search(r"#(\S+?)\.(\S+)", body).groups()
    return {"id": order_id, "key": key}


def test_pix_code_matches_the_example_of_the_central_bank():
    assert pix_code("123e4567-e12b-12d1-a456-426655440000", "Fulano de Tal", "BRASILIA", "***") == (
        "00020126580014br.gov.bcb.pix0136123e4567-e12b-12d1-a456-426655440000"
        "5204000053039865802BR5913Fulano de Tal6008BRASILIA62070503***63041D3D"
    )


def test_sale_stays_closed_without_settings(client):
    assert client.get("/api/v1/orders/offer").json()["available"] is False
    refused = client.post("/api/v1/orders", json=ORDER)
    assert (refused.status_code, refused.json()["detail"]) == (503, "sales_closed")


def test_order_is_released_only_by_the_seller(shop):
    assert shop.get("/api/v1/orders/offer").json() == {
        "available": True, "price_cents": 1490, "hours": 24
    }
    created = shop.post("/api/v1/orders", json=ORDER)
    assert created.status_code == 201, created.text
    order = created.json()
    code = order["pix"]["code"]
    assert "540514.90" in code and "Estudio de Teste" in code and "Sao Paulo" in code
    assert f"ARCANA{order['number']}" in code and crc16(code[:-4]) == code[-4:]
    assert order["pix"]["receiver"] == "Estúdio de Teste"
    assert order["recipe"] == RECIPE and order["status"] == "waiting"

    to_seller, to_buyer = (next(m for m in mails() if m[0] == who)
                           for who in ("seller@example.com", "marina@example.com"))
    buyer, seller = ticket(to_buyer[2]), ticket(to_seller[2])
    assert buyer == {"id": order["id"], "key": order["key"]} and seller["key"] != buyer["key"]
    assert "release_key" not in order and seller["key"] not in created.text

    for _ in range(2):
        assert shop.post("/api/v1/orders/paid", json=buyer).json()["status"] == "checking"
    assert len(mails()) == 3
    # The link of the buyer does not open the door of the seller.
    assert shop.post("/api/v1/orders/release", json=buyer).status_code == 404
    assert shop.post("/api/v1/orders/open", json=buyer).json()["status"] == "checking"
    assert shop.post("/api/v1/orders/review", json=seller).json()["pix_id"] in code
    # Saying that the Pix was sent does not open the clean file.
    early = shop.post("/api/v1/orders/file", json={**buyer, "file": "a4-pdf"})
    assert (early.status_code, early.json()["detail"]) == (409, "order_not_released")
    for _ in range(2):
        assert shop.post("/api/v1/orders/release", json=seller).json()["status"] == "released"
    assert len(mails()) == 4
    opened = shop.post("/api/v1/orders/open", json=buyer).json()
    assert opened["status"] == "released" and opened["pix"] is None
    assert shop.post("/api/v1/orders/paid", json=buyer).json()["status"] == "released"
    for name, kind, start in (
        ("a4-pdf", "application/pdf", b"%PDF"), ("a4-png", "image/png", b"\x89PNG"),
        ("story", "image/jpeg", b"\xff\xd8"),
    ):
        file = shop.post("/api/v1/orders/file", json={**buyer, "file": name})
        assert file.headers["content-type"] == kind and file.content.startswith(start)
    assert shop.post("/api/v1/orders/file", json={**buyer, "file": "a0"}).status_code == 422
    # Neither another key nor the one of the seller brings the file.
    assert shop.post("/api/v1/orders/file", json={**seller, "file": "story"}).status_code == 404


def test_order_refuses_what_cannot_be_drawn(shop):
    for change in ({"time": "25:00"}, {"palette": "../x"}, {"date": "2019-02-30"}, {"more": 1}):
        body = {**ORDER, "recipe": {**RECIPE, **change}}
        assert shop.post("/api/v1/orders", json=body).status_code == 422
    assert mails() == []


def test_mail_of_an_order_survives_an_outage(shop, monkeypatch):
    shop.post("/api/v1/orders", json=ORDER)
    sent = []

    def send(url, **kwargs):
        sent.append(kwargs["json"])
        status = 500 if len(sent) == 1 else 200
        return httpx.Response(status, request=httpx.Request("POST", url), json={})

    monkeypatch.setattr("app.jobs.mail_worker.httpx.post", send)
    assert process_one() and process_one()
    # The one that failed waits for its turn instead of holding the other.
    assert not process_one()
    assert {m["to"][0] for m in sent} == {"seller@example.com", "marina@example.com"}
    assert all(m["reply_to"] == "seller@example.com" for m in sent)
    with Session(get_engine()) as db:
        db.scalar(select(Mail)).due = 0
        db.commit()
    assert process_one()
    assert mails() == []


def test_abandoned_orders_are_forgotten(shop):
    first = shop.post("/api/v1/orders", json=ORDER).json()
    second = shop.post("/api/v1/orders", json=ORDER).json()
    shop.post("/api/v1/orders/paid", json={"id": second["id"], "key": second["key"]})
    with Session(get_engine()) as db:
        for order in db.scalars(select(Order)):
            order.created_at = now() - 31 * 86400
        db.commit()
        forget_abandoned(db)
        assert [o.number for o in db.scalars(select(Order))] == [second["number"]]
    assert shop.post(
        "/api/v1/orders/open", json={"id": first["id"], "key": first["key"]}
    ).status_code == 404


def test_refund_takes_the_file_away_and_holds_the_next_order(shop):
    def act(path, who):
        return shop.post(f"/api/v1/orders/{path}", json=who)

    def keys(number):
        found = [m for m in mails() if m[1].startswith(f"Pedido {number}, ")]
        return ticket(found[0][2])

    first = shop.post("/api/v1/orders", json=ORDER).json()
    buyer, seller = {"id": first["id"], "key": first["key"]}, keys(first["number"])
    # There is nothing to give back before a payment.
    assert act("refund", seller).status_code == 409
    act("release", seller)
    assert act("file", {**buyer, "file": "story"}).status_code == 200
    assert act("refund", buyer).status_code == 404
    sent = len(mails())
    for _ in range(2):
        assert act("refund", seller).json()["status"] == "refunded"
    assert len(mails()) == sent + 1
    assert act("file", {**buyer, "file": "story"}).status_code == 409
    assert act("open", buyer).json()["status"] == "refunded"
    # An old link of the seller does not give the file again.
    assert act("release", seller).status_code == 409

    second = shop.post("/api/v1/orders", json={**ORDER, "email": "MARINA@example.com"}).json()
    buyer, seller = {"id": second["id"], "key": second["key"]}, keys(second["number"])
    assert (second["status"], second["pix"]) == ("held", None)
    assert act("paid", buyer).json()["status"] == "held"
    assert act("release", seller).status_code == 409
    assert act("approve", buyer).status_code == 404
    for _ in range(2):
        assert act("approve", seller).json()["status"] == "waiting"
    assert act("open", buyer).json()["pix"]["code"]
    other = shop.post("/api/v1/orders", json={**ORDER, "email": "other@example.com"}).json()
    assert other["status"] == "waiting" and other["pix"]


def test_order_keys_are_not_kept_in_plain_text(shop):
    order = shop.post("/api/v1/orders", json=ORDER).json()
    with Session(get_engine()) as db:
        row = db.scalar(select(Order))
        kept = (row.key_hash, row.release_key_hash)
    assert order["key"] not in kept
    assert all(len(value) == 64 for value in kept)
    # The key the buyer holds still opens the order.
    assert shop.post(
        "/api/v1/orders/open", json={"id": order["id"], "key": order["key"]}
    ).status_code == 200
