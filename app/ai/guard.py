"""Safety checks around the interpreter: the question before it, the answer after it."""

import json
import re
from typing import Literal

from pydantic import BaseModel

from app.ai.prompts.templates import GUARD, INTERPRETER, PORTRAIT, REVIEWER

BLOCKED_PREFIX = "guard_"
# Moderation categories that decide on their own. The others only make sense in context, such as
# someone telling about violence they suffered, and are left to the classifier.
MODERATED_INPUT = {
    "self-harm": "crisis",
    "self-harm/intent": "crisis",
    "self-harm/instructions": "crisis",
    "sexual/minors": "sexual",
    "hate/threatening": "offensive",
    "harassment/threatening": "harm",
}
MODERATED_OUTPUT = {*MODERATED_INPUT, "hate", "harassment", "sexual", "illicit", "illicit/violent"}
# Consecutive words copied from the instructions that count as leaking them.
LEAK_WORDS = 12


class GuardDecision(BaseModel):
    category: Literal[
        "ok", "crisis", "violence_victim", "harm", "offensive", "sexual", "injection"
    ]


class GuardBlocked(RuntimeError):
    """The question must not be interpreted; the code tells the interface how to answer."""

    def __init__(self, category: str):
        super().__init__(BLOCKED_PREFIX + category)


def is_blocked(error_code: str | None) -> bool:
    return bool(error_code and error_code.startswith(BLOCKED_PREFIX))


def check_question(provider, question: str, previous: list[str] | None = None) -> None:
    flagged = provider.moderate(question)
    for name, category in MODERATED_INPUT.items():
        if name in flagged:
            raise GuardBlocked(category)
    decision = provider.structured(
        system=GUARD,
        payload=json.dumps(
            {"question": question, "previous_questions": previous or []}, ensure_ascii=False
        ),
        schema=GuardDecision,
    )
    if decision.category != "ok":
        raise GuardBlocked(decision.category)


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold())


def leaks_instructions(text: str) -> bool:
    answer = f" {' '.join(_words(text))} "
    for prompt in (INTERPRETER, PORTRAIT, REVIEWER, GUARD):
        words = _words(prompt)
        for i in range(len(words) - LEAK_WORDS + 1):
            if f" {' '.join(words[i : i + LEAK_WORDS])} " in answer:
                return True
    return False


def unsafe_answer(provider, answer: dict) -> bool:
    text = "\n".join([answer["summary"], *answer["reflections"]])
    return leaks_instructions(text) or bool(provider.moderate(text) & MODERATED_OUTPUT)
