from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.modules.sky.schemas import Recipe


class NewOrder(BaseModel):
    email: EmailStr
    recipe: Recipe
    captcha_token: str | None = Field(default=None, max_length=2048)


class Ticket(BaseModel):
    id: str = Field(min_length=1, max_length=36)
    key: str = Field(min_length=20, max_length=64)


class FileTicket(Ticket):
    file: Literal["a4-pdf", "a4-png", "a3-pdf", "a3-png", "story"]


class OfferOut(BaseModel):
    available: bool
    price_cents: int
    hours: int


class PixOut(BaseModel):
    code: str
    receiver: str


# "held" waits for the seller before any payment; "refunded" has its money back, and no file.
Status = Literal["held", "waiting", "checking", "released", "refunded"]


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
