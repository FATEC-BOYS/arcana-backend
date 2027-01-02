import pytest
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.guard import GuardDecision
from app.ai.providers.openai_provider import ProviderFailure
from app.core.config import get_settings
from app.db.models import Tally
from app.db.session import get_engine
from app.modules.care.routes import care_provider
from tests.support import FakeProvider

QUESTION = "O que eu faço com o que estou sentindo?"


class Judging(FakeProvider):
    category = "ok"

    def structured(self, *, system, payload, schema):
        assert schema == GuardDecision, "The care never interprets"
        return GuardDecision(category=self.category)


def ask(client, provider=None, question=QUESTION):
    if provider:
        client.app.dependency_overrides[care_provider] = lambda: provider
    return client.post("/api/v1/care", json={"question": question})


def counted():
    with Session(get_engine()) as db:
        return list(db.scalars(select(Tally.name).where(Tally.name.startswith("care"))))


@pytest.mark.parametrize("category", ["ok", "crisis", "violence_victim"])
def test_a_visitor_has_the_care_of_a_reading(client, category):
    provider = Judging()
    provider.category = category
    code = None if category == "ok" else f"guard_{category}"
    assert ask(client, provider).json() == {"code": code}
    assert counted() == ([f"care:{code}"] if code else [])


def test_says_when_it_cannot_care(client, monkeypatch):
    assert ask(client).status_code == 503

    class Down(Judging):
        def moderate(self, text):
            raise ProviderFailure("provider_rate_limited", retryable=True)

    assert ask(client, Down()).json()["detail"] == "care_unavailable"
    assert counted() == ["care:error:provider_rate_limited"]


def test_limits_each_address(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "care_attempt_limit", 1)
    assert [ask(client, Judging()).status_code for _ in range(2)] == [200, 429]


def test_visitors_have_a_budget_of_their_own(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "openai_api_key", SecretStr("test"))
    monkeypatch.setattr(settings, "daily_care_call_limit", 7)
    provider = care_provider()
    assert (provider.budget, provider.daily_calls) == ("care", 7)
