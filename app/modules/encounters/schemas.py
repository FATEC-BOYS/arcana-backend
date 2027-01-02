from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, field_validator

from app.core.text import clean_text


def valid_timezone(value: str) -> str:
    try:
        ZoneInfo(value)
    except (ValueError, OSError, LookupError) as exc:
        raise ValueError("Use an IANA timezone name") from exc
    return value


class Night(BaseModel):
    timezone: str = Field(min_length=1, max_length=64)

    _timezone = field_validator("timezone")(valid_timezone)


class Visit(Night):
    # The last card turned on this device: while its night lasts, it is the answer.
    claim: str | None = Field(None, max_length=200)


class Turn(Night):
    # The card a visitor turned before creating the diary, as signed by the API.
    claim: str | None = Field(None, max_length=200)


class Words(BaseModel):
    words: str = Field(max_length=280)

    @field_validator("words")
    @classmethod
    def clean(cls, value: str) -> str:
        return clean_text(value)


class EncounterOut(BaseModel):
    card_id: str
    name: str
    night: str
    words: str


class EncountersOut(BaseModel):
    total: int
    found: list[EncounterOut]
    tonight: EncounterOut | None
    next_night_at: int
    portrait_id: str | None


class VisitorCardOut(BaseModel):
    card_id: str
    name: str
    claim: str
    next_night_at: int
