from openai import APIError, OpenAI
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import private_key, take
from app.db.models import now
from app.db.session import get_engine


class ProviderUnavailable(RuntimeError):
    pass


class ProviderFailure(RuntimeError):
    def __init__(self, code: str, *, retryable: bool):
        super().__init__(code)
        self.retryable = retryable


def provider_error(exc: APIError) -> ProviderFailure:
    status = getattr(exc, "status_code", None)
    if status in (401, 403):
        return ProviderFailure("provider_auth_error", retryable=False)
    if status == 429:
        return ProviderFailure("provider_rate_limited", retryable=True)
    if status is None or status >= 500:
        return ProviderFailure("provider_temporarily_unavailable", retryable=True)
    return ProviderFailure("provider_invalid_request", retryable=False)


class OpenAIProvider:
    def __init__(self, client=None, *, budget="global", daily_calls=None, timeout=30):
        settings = get_settings()
        if client is None and not settings.openai_api_key:
            raise ProviderUnavailable("llm_not_configured")
        self.enforce_budget = client is None and settings.environment == "production"
        self.budget = budget
        self.daily_calls = daily_calls or settings.daily_provider_call_limit
        self.client = client or OpenAI(
            api_key=settings.openai_api_key.get_secret_value(), timeout=timeout, max_retries=0
        )
        self.model, self.embedding_model = settings.llm_model, settings.embedding_model
        self.moderation_model = settings.moderation_model
        self.input_tokens = self.output_tokens = self.embedding_tokens = self.calls = 0

    def _reserve_call(self):
        if self.enforce_budget:
            day = now() // 86400
            with Session(get_engine()) as db:
                if not take(
                    db, private_key(f"provider:{self.budget}", str(day)),
                    self.daily_calls, (day + 1) * 86400,
                ):
                    raise ProviderUnavailable("provider_daily_budget_exhausted")
        self.calls += 1

    def structured(self, *, system: str, payload: str, schema):
        if len(payload) > get_settings().max_context_chars:
            raise ProviderUnavailable("context_limit_exceeded")
        self._reserve_call()
        try:
            result = self.client.chat.completions.parse(
                model=self.model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": payload},
                ],
                response_format=schema,
                max_completion_tokens=1800,
            )
        except APIError as exc:
            raise provider_error(exc) from None
        except (ValidationError, ValueError):
            raise ProviderUnavailable("invalid_model_output") from None
        if result.usage:
            self.input_tokens += result.usage.prompt_tokens
            self.output_tokens += result.usage.completion_tokens
        content = result.choices[0].message.parsed
        if content is None:
            raise ProviderUnavailable("model_refused_or_incomplete")
        return content

    def moderate(self, text: str) -> set[str]:
        """Names of the flagged categories. The endpoint is free and does not use tokens."""
        self._reserve_call()
        try:
            result = self.client.moderations.create(model=self.moderation_model, input=text)
        except APIError as exc:
            raise provider_error(exc) from None
        categories = result.results[0].categories.model_dump(by_alias=True)
        return {name for name, flagged in categories.items() if flagged}

    def embed(self, text: str) -> list[float]:
        self._reserve_call()
        try:
            result = self.client.embeddings.create(
                model=self.embedding_model, input=text, dimensions=1536
            )
        except APIError as exc:
            raise provider_error(exc) from None
        if result.usage:
            self.embedding_tokens += result.usage.total_tokens
        vector = result.data[0].embedding
        if len(vector) != 1536:
            raise ProviderUnavailable("embedding_dimension_mismatch")
        return vector
