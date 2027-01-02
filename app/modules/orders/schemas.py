from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

from app.modules.encounters.schemas import valid_timezone

Name = Annotated[str, Field(pattern=r"^[a-z]{1,20}$")]


class Place(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(min_length=1, max_length=160)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    timezone: Annotated[str, Field(min_length=1, max_length=64), AfterValidator(valid_timezone)]


class Recipe(BaseModel):
    """What the person chose: enough to draw the same frame again."""

    model_config = ConfigDict(extra="forbid")
    model: Name
    palette: Name
    date: date
    time: str | None = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    second: bool
    place: Place
    title: str = Field(max_length=80)
    names: str = Field(max_length=80)


class NewOrder(BaseModel):
    email: EmailStr
    recipe: Recipe
    captcha_token: str | None = Field(default=None, max_length=2048)


class Ticket(BaseModel):
    id: str = Field(min_length=1, max_length=36)
    key: str = Field(min_length=20, max_length=64)


class OfferOut(BaseModel):
    available: bool
    price_cents: int
    hours: int


class PixOut(BaseModel):
    code: str
    receiver: str


Status = Literal["waiting", "checking", "released"]


class OrderOut(BaseModel):
    id: str
    number: int
    price_cents: int
    hours: int
    email: str
    recipe: Recipe
    status: Status
    pix: PixOut | None


class CreatedOut(OrderOut):
    key: str


class ReviewOut(BaseModel):
    """What the seller sees before releasing an order."""

    number: int
    price_cents: int
    email: str
    title: str
    status: Status
    pix_id: str
    created_at: int
