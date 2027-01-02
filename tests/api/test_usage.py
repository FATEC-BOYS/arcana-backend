from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session

from app.ai.guard import GuardDecision
from app.core import usage
from app.core.config import get_settings
from app.db.models import User
from app.db.session import get_engine
from app.jobs.worker import process_one
from tests.support import FakeProvider, create_reading


class Crisis(FakeProvider):
    def structured(self, **kwargs):
        if kwargs["schema"] is GuardDecision:
            return GuardDecision(category="crisis")
        return super().structured(**kwargs)


def used(client, auth, kind="reading"):
    return client.get("/api/v1/me/usage", headers=auth).json()["quotas"][kind]["used"]


def test_the_day_turns_at_midnight_of_the_house():
    before, after = (
        int(datetime(2027, 1, 3, h, m, tzinfo=UTC).timestamp()) for h, m in ((2, 59), (3, 0))
    )
    assert usage.day_of(after) == usage.day_of(before) + 1
    assert usage.day_ends(usage.day_of(before)) == after


def test_five_readings_a_day_unless_told_otherwise(client, auth):
    told = client.get("/api/v1/me/usage", headers=auth).json()
    assert told["quotas"]["reading"] == {"used": 0, "limit": 5, "remaining": 5}
    assert told["timezone"] == get_settings().report_timezone
    assert told["messages_per_reading"] == get_settings().max_messages_per_reading


def test_a_failure_of_the_house_is_not_spent(client, auth):
    reading = create_reading(client, auth)
    assert used(client, auth) == 1
    process_one()  # There is no model in the tests.
    assert used(client, auth) == 0
    assert client.post(f"/api/v1/readings/{reading['id']}/retry", headers=auth).status_code == 202
    assert used(client, auth) == 1
    process_one(FakeProvider)
    assert used(client, auth) == 1

    sent = client.post(
        f"/api/v1/readings/{reading['id']}/messages",
        headers={**auth, "Idempotency-Key": "usage-message-1"},
        json={"question": "Pode explicar melhor?"},
    )
    assert sent.status_code == 202 and used(client, auth, "message") == 1
    process_one()
    assert used(client, auth, "message") == 0 and used(client, auth) == 1


def test_a_question_answered_with_care_stays_counted(client, auth):
    reading = create_reading(client, auth)
    process_one(Crisis)
    found = client.get(f"/api/v1/readings/{reading['id']}", headers=auth).json()
    assert found["error_code"] == "guard_crisis"
    assert used(client, auth) == 1


@pytest.mark.parametrize("kind", ["reading", "message"])
def test_nothing_is_given_back_twice_below_zero(client, auth, kind):
    with Session(get_engine()) as db:
        user_id = db.query(User.id).scalar()
        usage.give_back(db, user_id, kind, usage.now())
        db.commit()
    assert used(client, auth, kind) == 0
