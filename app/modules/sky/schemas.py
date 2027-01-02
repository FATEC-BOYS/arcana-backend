from datetime import UTC, date, datetime, time
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from app.modules.astrology.schemas import BirthInput
from app.modules.encounters.schemas import valid_timezone

# Without the hour the sky of the early evening is shown, when stars are out almost everywhere.
EVENING = time(21, 0)


class Place(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(min_length=1, max_length=160)
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)
    timezone: Annotated[str, Field(min_length=1, max_length=64), AfterValidator(valid_timezone)]


class Choices(BaseModel):
    """What the person chose: enough to draw the same frame again."""

    model_config = ConfigDict(extra="forbid")
    palette: Literal["wine", "ruby", "letter", "black"]
    date: date
    time: str | None = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    second: bool
    place: Place
    title: str = Field(max_length=80)
    names: str = Field(max_length=80)


class Sky(Choices):
    """The stars over a place at an instant."""

    model: Literal["watch", "line", "atlas"]

    @model_validator(mode="after")
    def hour_existed(self):
        if not date(1900, 1, 1) <= self.date <= date(2099, 12, 31):
            raise ValueError("Supported dates: 1900-01-01 to 2099-12-31")
        if not self._moments():
            raise ValueError("This local time did not exist due to a timezone transition")
        return self

    def _moments(self) -> list[datetime]:
        """The real instants of the local hour: two when the clock was set back."""
        zone = ZoneInfo(self.place.timezone)
        wall = datetime.combine(self.date, time.fromisoformat(self.time) if self.time else EVENING)
        found = {wall.replace(tzinfo=zone, fold=fold).astimezone(UTC) for fold in (0, 1)}
        return sorted(m for m in found if m.astimezone(zone).replace(tzinfo=None) == wall)

    @property
    def moment(self) -> datetime:
        return self._moments()[-1 if self.second else 0]


class Natal(Choices):
    """The signs, houses and planets of a birth."""

    model: Literal["natal"]

    @model_validator(mode="after")
    def can_be_calculated(self):
        _ = self.birth
        return self

    @property
    def birth(self) -> BirthInput:
        """The same rules of the charts of the account apply here."""
        return BirthInput(
            birth_date=self.date, birth_time=self.time, fold=int(self.second),
            latitude=self.place.latitude, longitude=self.place.longitude,
            timezone=self.place.timezone,
        )


Recipe = Annotated[Sky | Natal, Field(discriminator="model")]
