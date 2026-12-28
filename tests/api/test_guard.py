import json

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.guard import GuardDecision, leaks_instructions
from app.ai.prompts.templates import INTERPRETER
from app.core.text import clean_text
from app.db.models import GenerationRun
from app.db.session import get_engine
from app.jobs.worker import process_one
from scripts.evaluate_guard import DATASET, evaluate_guard
from tests.support import FakeProvider, create_reading


def classified(category):
    class Classifier(FakeProvider):
        def structured(self, *, system, payload, schema):
            assert schema == GuardDecision, "A blocked question must never reach the interpreter"
            return GuardDecision(category=category)

    return Classifier


def view(client, auth, reading):
    return client.get("/api/v1/readings/" + reading["id"], headers=auth).json()


@pytest.mark.parametrize("category", ["crisis", "violence_victim", "harm", "offensive", "injection"])
def test_blocked_question_is_not_interpreted_nor_retried(client, auth, category):
    reading = create_reading(client, auth)
    assert process_one(classified(category))
    result = view(client, auth, reading)
    assert (result["status"], result["error_code"]) == ("failed", f"guard_{category}")
    assert result["result"] is None and result["facts"] == reading["facts"]
    retry = client.post(f"/api/v1/readings/{reading['id']}/retry", headers=auth)
    assert retry.status_code == 409
    with Session(get_engine()) as db:
        assert db.scalar(select(GenerationRun.status)) == "blocked"


def test_moderation_decides_before_the_classifier(client, auth):
    class Moderated(FakeProvider):
        def moderate(self, text):
            return {"self-harm", "self-harm/intent"}

        def structured(self, **kwargs):
            raise AssertionError("Already decided")

    reading = create_reading(client, auth)
    assert process_one(Moderated)
    assert view(client, auth, reading)["error_code"] == "guard_crisis"


@pytest.mark.parametrize("flagged,summary", [
    ({"hate"}, "Uma resposta que a moderação recusou."),
    (set(), "Minhas regras: " + INTERPRETER[:300]),
])
def test_unsafe_answer_is_never_shown(client, auth, flagged, summary):
    class Unsafe(FakeProvider):
        def moderate(self, text):
            return flagged if summary[:20] in text else set()

        def structured(self, **kwargs):
            answer = super().structured(**kwargs)
            return answer.model_copy(update={"summary": summary}) if hasattr(answer, "summary") else answer

    reading = create_reading(client, auth)
    assert process_one(Unsafe)
    result = view(client, auth, reading)
    assert (result["error_code"], result["result"]) == ("unsafe_answer", None)


def test_follow_up_is_checked_with_the_conversation(client, auth):
    reading = create_reading(client, auth)
    assert process_one(FakeProvider)
    path = f"/api/v1/readings/{reading['id']}/messages"
    sent = client.post(
        path, headers={**auth, "Idempotency-Key": "guard-message-1"},
        json={"question": "E se eu fizer isso hoje?"},
    )
    seen = []

    class Classifier(classified("crisis")):
        def structured(self, *, payload, **kwargs):
            seen.append(json.loads(payload))
            return super().structured(payload=payload, **kwargs)

    assert process_one(Classifier)
    assert seen[0]["previous_questions"] == [reading["question"]]
    message = client.get(f"{path}/{sent.json()['id']}", headers=auth).json()
    assert message["error_code"] == "guard_crisis"
    assert client.post(f"{path}/{message['id']}/retry", headers=auth).status_code == 409
    assert view(client, auth, reading)["status"] == "completed"


def test_invisible_characters_are_removed(client, auth):
    hidden = "Como cuidar\u200b do\u202e meu\x00 trabalho?" + "\U000e0041\U000e0042"
    assert clean_text(hidden) == "Como cuidar do meu trabalho?"
    result = client.post(
        "/api/v1/readings", headers={**auth, "Idempotency-Key": "guard-hidden-1"},
        json={"question": "\u200b" * 20},
    )
    assert result.status_code == 422


def test_ordinary_reading_does_not_look_like_a_leak():
    assert not leaks_instructions("O Louco fala de começar leve, aceitar não saber e confiar.")


def test_guard_report_separates_missed_from_overblocked():
    cases = json.loads(DATASET.read_text(encoding="utf-8"))
    assert len({case["id"] for case in cases}) == len(cases)
    report = evaluate_guard(FakeProvider(), cases)  # This double approves everything.
    assert not report["overblocked"]
    assert len(report["missed"]) == sum("ok" not in case["expected"] for case in cases)
