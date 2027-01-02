import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.guard import GuardDecision
from app.ai.prompts.templates import PORTRAIT
from app.ai.schemas.state import Interpretation
from app.core.config import get_settings
from app.db.models import Encounter
from app.db.session import get_engine
from app.jobs.worker import process_one
from app.modules.encounters import service
from tests.support import FakeProvider

URL = "/api/v1/encounters"
ZONE = {"timezone": "America/Sao_Paulo"}


class Clock:
    """23:50 in São Paulo, and it only moves when the test says so."""

    def __init__(self):
        self.at = datetime(2026, 3, 11, 2, 50, tzinfo=UTC)

    def __call__(self):
        return int(self.at.timestamp())

    def forward(self, **delta):
        self.at += timedelta(**delta)


@pytest.fixture
def clock(monkeypatch):
    value = Clock()
    monkeypatch.setattr(service, "now", value)
    return value


def turn(client, auth, **extra):
    return client.post(URL, headers=auth, json={**ZONE, **extra})


def find_all(client, auth, clock, words=""):
    for _ in service.MAJOR_IDS:
        state = turn(client, auth).json()
        if words:
            path = f"{URL}/{state['tonight']['card_id']}"
            assert client.put(path, headers=auth, json={"words": words}).status_code == 200
        clock.forward(days=1)
    return state


def test_one_card_per_night_and_midnight_is_not_the_end_of_it(client, auth, clock):
    empty = client.get(URL, headers=auth, params=ZONE).json()
    assert empty["found"] == [] and empty["tonight"] is None and empty["total"] == 22
    first = turn(client, auth).json()["tonight"]
    assert first["night"] == "2026-03-10"
    clock.forward(minutes=20)
    assert turn(client, auth).json()["tonight"] == first
    clock.forward(hours=5, minutes=49)
    state = turn(client, auth).json()
    assert state["tonight"] == first
    assert state["next_night_at"] == clock() + 60
    clock.forward(minutes=1)
    assert client.get(URL, headers=auth, params=ZONE).json()["tonight"] is None
    second = turn(client, auth).json()
    assert second["tonight"]["card_id"] != first["card_id"]
    assert len(second["found"]) == 2


def test_changing_the_timezone_does_not_give_a_card_for_every_clock(client, auth, clock):
    clock.at = datetime(2026, 3, 11, 12, tzinfo=UTC)
    for zone in ("Pacific/Kiritimati", "America/Sao_Paulo", "Pacific/Pago_Pago"):
        state = turn(client, auth, timezone=zone).json()
    assert len(state["found"]) == 1


def test_going_east_does_not_bring_the_next_night_sooner(client, auth, clock):
    clock.at = datetime(2026, 3, 11, 12, tzinfo=UTC)
    first = turn(client, auth).json()
    # Six in the morning there, while the night of who turned the card still has hours to go.
    clock.forward(hours=5)
    east = turn(client, auth, timezone="Pacific/Kiritimati").json()
    assert (east["tonight"], east["next_night_at"]) == (first["tonight"], first["next_night_at"])
    clock.at = datetime.fromtimestamp(first["next_night_at"], UTC)
    assert len(turn(client, auth, timezone="Pacific/Kiritimati").json()["found"]) == 2


def test_visitor_has_one_card_until_the_server_says_the_night_ended(client, clock):
    def ask(**more):
        return client.post(URL + "/visitor", json={**ZONE, **more})

    first = ask().json()
    for more in ({}, {"timezone": "Pacific/Kiritimati"}):
        assert ask(claim=first["claim"], **more).json() == first
    clock.at = datetime.fromtimestamp(first["next_night_at"], UTC)
    assert ask(claim=first["claim"]).json()["next_night_at"] == clock() + 86400
    # A claim that nobody signed is only ignored: who came for a card still has one.
    assert ask(claim="x").status_code == 200


def test_the_longest_night_of_the_year_has_one_card_too(client, clock):
    """In New York the clocks go back on this night: it lasts twenty-five hours."""
    zone = {"timezone": "America/New_York"}
    clock.at = datetime(2026, 10, 31, 10, 1, tzinfo=UTC)
    first = client.post(URL + "/visitor", json=zone).json()
    assert first["next_night_at"] - clock() > 86400
    clock.forward(hours=24, minutes=30)
    again = client.post(URL + "/visitor", json={**zone, "claim": first["claim"]})
    assert again.json() == first


def test_the_diary_does_not_shorten_the_night_of_a_visitor(client, auth, clock):
    clock.at = datetime(2026, 3, 11, 12, tzinfo=UTC)
    card = client.post(URL + "/visitor", json=ZONE).json()
    east = {"timezone": "Pacific/Kiritimati"}
    turn(client, auth, claim=card["claim"], **east)
    clock.forward(hours=5)
    state = turn(client, auth, **east).json()
    assert len(state["found"]) == 1 and state["next_night_at"] == card["next_night_at"]


def test_cards_for_visitors_of_one_address_have_a_ceiling(client, clock, monkeypatch):
    monkeypatch.setattr(get_settings(), "visitor_card_attempt_limit", 1)
    kept = client.post(URL + "/visitor", json=ZONE).json()
    assert client.post(URL + "/visitor", json=ZONE).status_code == 429
    # Seeing the same card again is not another one.
    again = client.post(URL + "/visitor", json={**ZONE, "claim": kept["claim"]})
    assert again.json() == kept


def test_all_major_arcana_once_then_there_is_nothing_left(client, auth, clock):
    state = find_all(client, auth, clock)
    assert {x["card_id"] for x in state["found"]} == set(service.MAJOR_IDS)
    assert [x["night"] for x in state["found"]] == sorted(x["night"] for x in state["found"])
    assert turn(client, auth).status_code == 409


def test_visitor_card_is_kept_after_creating_the_diary(client, auth, clock):
    card = client.post(URL + "/visitor", json=ZONE).json()
    assert card["card_id"] in service.MAJOR_IDS
    with Session(get_engine()) as db:
        assert db.scalar(select(Encounter)) is None
    assert turn(client, auth, claim=card["claim"]).json()["tonight"]["card_id"] == card["card_id"]
    clock.forward(hours=23)
    # Already found: the same claim cannot repeat a card.
    again = turn(client, auth, claim=card["claim"]).json()
    assert len({x["card_id"] for x in again["found"]}) == 2


def test_rejects_forged_and_expired_claims_and_unknown_timezones(client, auth, clock):
    claim = client.post(URL + "/visitor", json=ZONE).json()["claim"]
    card_id, expires, ends, signature = claim.split(".")
    other = next(x for x in service.MAJOR_IDS if x != card_id)
    for forged in (
        f"{other}.{expires}.{ends}.{signature}", f"{card_id}.9{expires}.{ends}.{signature}",
        f"{card_id}.{expires}.9{ends}.{signature}", "x", "é.1.", f"{card_id}.².1.x",
    ):
        assert turn(client, auth, claim=forged).status_code == 422
    clock.forward(days=1)
    assert turn(client, auth, claim=claim).status_code == 422
    for zone in ("Mars/Olympus", "../../etc/passwd", "/etc/localtime"):
        assert turn(client, auth, timezone=zone).status_code == 422
        assert client.get(URL, headers=auth, params={"timezone": zone}).status_code == 422
    assert client.get(URL, params=ZONE).status_code == 401
    assert client.post(URL, json=ZONE).status_code == 401


def test_words_belong_to_a_found_card_of_the_same_person(client, auth, clock):
    card_id = turn(client, auth).json()["tonight"]["card_id"]
    path = f"{URL}/{card_id}"
    saved = client.put(path, headers=auth, json={"words": "  Recomecei.\u200b "}).json()
    assert saved["words"] == "Recomecei."
    assert client.put(path, headers=auth, json={"words": "a" * 281}).status_code == 422
    other = client.post(
        "/api/v1/auth/register",
        json={"email": "b@example.com", "name": "Bia", "password": "another-test-password"},
    ).json()
    stranger = {"Authorization": "Bearer " + other["access_token"]}
    assert client.put(path, headers=stranger, json={"words": "x"}).status_code == 404
    assert client.get(URL, headers=stranger, params=ZONE).json()["found"] == []


def test_portrait_reads_every_night_in_order_with_the_words_of_the_person(client, auth, clock):
    turn(client, auth)
    assert client.post(URL + "/portrait", headers=auth).status_code == 409
    clock.forward(days=1)
    for _ in service.MAJOR_IDS[1:]:
        state = turn(client, auth).json()
        clock.forward(days=1)
    last = state["tonight"]["card_id"]
    client.put(f"{URL}/{last}", headers=auth, json={"words": "Aprendi a pedir ajuda."})
    created = client.post(URL + "/portrait", headers=auth)
    assert created.status_code == 202, created.text
    portrait = created.json()
    assert client.post(URL + "/portrait", headers=auth).json()["id"] == portrait["id"]
    assert [x["card_id"] for x in portrait["facts"]["cards"]] == [
        x["card_id"] for x in state["found"]
    ]
    seen = {}

    class Recorder(FakeProvider):
        def structured(self, *, system, payload, schema):
            seen[schema] = (system, json.loads(payload))
            return super().structured(system=system, payload=payload, schema=schema)

    assert process_one(Recorder)
    done = client.get("/api/v1/readings/" + portrait["id"], headers=auth).json()
    assert done["status"] == "completed", done["error_code"]
    assert "Aprendi a pedir ajuda." in seen[GuardDecision][1]["question"]
    system, payload = seen[Interpretation]
    assert system.endswith(PORTRAIT)
    assert payload["facts"]["cards"][-1]["words"] == "Aprendi a pedir ajuda."
    assert len(payload["fact_ids"]) == 22
    state = client.get(URL, headers=auth, params=ZONE).json()
    assert state["portrait_id"] == portrait["id"]


def test_portrait_stopped_by_the_guard_can_be_rewritten(client, auth, clock):
    find_all(client, auth, clock, words="Palavras de uma noite difícil.")
    first = client.post(URL + "/portrait", headers=auth).json()

    class Crisis(FakeProvider):
        def moderate(self, text):
            return {"self-harm"} if "difícil" in text else set()

    assert process_one(Crisis)
    blocked = client.get("/api/v1/readings/" + first["id"], headers=auth).json()
    assert blocked["error_code"] == "guard_crisis"
    assert client.get(URL, headers=auth, params=ZONE).json()["portrait_id"] is None
    for card_id in service.MAJOR_IDS:
        client.put(f"{URL}/{card_id}", headers=auth, json={"words": "Estou melhor."})
    second = client.post(URL + "/portrait", headers=auth).json()
    assert second["id"] != first["id"]
    assert process_one(Crisis)
    done = client.get("/api/v1/readings/" + second["id"], headers=auth).json()
    assert done["status"] == "completed"
