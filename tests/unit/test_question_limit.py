import pytest
from pydantic import ValidationError

from app.modules.readings.schemas import QUESTION_MAX, CreateReading, MessageInput


@pytest.mark.parametrize("model", [CreateReading, MessageInput])
def test_questions_have_a_limit(model):
    assert model(question="a" * QUESTION_MAX)
    with pytest.raises(ValidationError):
        model(question="a" * (QUESTION_MAX + 1))
