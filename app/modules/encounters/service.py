"""The nameless card: one major arcana per night, never repeated, until the card is the person."""

from datetime import datetime, time, timedelta
from hmac import compare_digest
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.guard import is_blocked
from app.core.config import get_settings
from app.core.rate_limit import private_key
from app.core.security import check_bucket
from app.core.tally import add
from app.core.usage import reserve_usage
from app.db.models import Encounter, Reading, User, now, uid
from app.modules.cards.catalog import CARD_BY_ID, CARDS
from app.modules.cards.service import draw_cards
from app.modules.readings.service import queue_reading

MAJOR_IDS = [card["id"] for card in CARDS if card["arcana"] == "major"]
PORTRAIT = "portrait"
PORTRAIT_QUESTION = "Quem aparece na carta sem nome depois de todas as noites?"
CLAIM_SECONDS = 86400


def current_night(timezone: str) -> tuple[str, int]:
    """The local date the night began, and when the next one begins.

    A night crosses midnight: someone who plays at 23:50 and at 00:10 is still in the same one.
    """
    zone, ends = ZoneInfo(timezone), get_settings().night_ends_hour
    night = (datetime.fromtimestamp(now(), zone) - timedelta(hours=ends)).date()
    following = datetime.combine(night + timedelta(days=1), time(ends), zone)
    return night.isoformat(), int(following.timestamp())


def found_by(db: Session, user_id: str) -> list[Encounter]:
    return list(
        db.scalars(select(Encounter).where(Encounter.user_id == user_id).order_by(Encounter.night))
    )


def of_tonight(found: list[Encounter], night: str) -> Encounter | None:
    # ">=": travelling west, or changing the clock, never gives a second card.
    last = found[-1] if found else None
    return last if last and (last.night >= night or (last.ends or 0) > now()) else None


def encounter_view(row: Encounter) -> dict:
    return {
        "card_id": row.card_id,
        "name": CARD_BY_ID[row.card_id]["name"],
        "night": row.night,
        "words": row.words,
    }


def latest_portrait(db: Session, user_id: str) -> Reading | None:
    """A portrait stopped by the guard does not count: the person may rewrite and ask again."""
    row = db.scalar(
        select(Reading)
        .where(Reading.user_id == user_id, Reading.facts["spread"].as_string() == PORTRAIT)
        .order_by(Reading.created_at.desc(), Reading.id)
        .limit(1)
    )
    return None if row is None or is_blocked(row.error_code) else row


def state_view(db: Session, user: User, timezone: str) -> dict:
    night, next_night_at = current_night(timezone)
    found = found_by(db, user.id)
    tonight = of_tonight(found, night)
    if tonight and tonight.ends:
        # Further east the day has turned already, and only the night of the card is missing.
        early = tonight.night < night
        next_night_at = tonight.ends if early else max(next_night_at, tonight.ends)
    portrait = latest_portrait(db, user.id)
    return {
        "total": len(MAJOR_IDS),
        "found": [encounter_view(row) for row in found],
        "tonight": encounter_view(tonight) if tonight else None,
        "next_night_at": next_night_at,
        "portrait_id": portrait.id if portrait else None,
    }


def sign_claim(card_id: str, expires: int, ends: int) -> str:
    """A card, until when a diary may receive it, and when its night ends."""
    told = f"{card_id}.{expires}.{ends}"
    return f"{told}.{private_key('visitor-card', told)}"


def read_claim(claim: str) -> tuple[str, int]:
    """The card and the end of its night, by what was signed and by the clock of the server."""
    card_id, *rest = claim.split(".")
    valid = (
        card_id in MAJOR_IDS
        and len(rest) == 3
        and all(x.isascii() and x.isdecimal() for x in rest[:2])
        and compare_digest(claim.encode(), sign_claim(card_id, int(rest[0]), int(rest[1])).encode())
    )
    if not valid or int(rest[0]) <= now():
        raise HTTPException(422, "Invalid or expired visitor card")
    return card_id, int(rest[1])


def still_tonight(claim: str | None) -> tuple[str, int] | None:
    try:
        card_id, ends = read_claim(claim or "")
    except HTTPException:
        return None
    return (card_id, ends) if ends > now() else None


def visitor_card(db: Session, address: str, timezone: str, claim: str | None) -> dict:
    """A real draw for someone without an account. Nothing is stored, and no model is called.

    Who shows the card of tonight gets it again, whatever the clock of the device says.
    """
    kept = still_tonight(claim)
    if kept is None:
        check_bucket(db, "visitor-card", address, get_settings().visitor_card_attempt_limit)
        card = draw_cards(MAJOR_IDS, 1, allow_reversed=False)[0]
        ends = current_night(timezone)[1]
        kept = card.card_id, ends
        # The night when the clocks go back is longer than a day.
        claim = sign_claim(card.card_id, max(now() + CLAIM_SECONDS, ends), ends)
    return {
        "card_id": kept[0], "name": CARD_BY_ID[kept[0]]["name"],
        "claim": claim, "next_night_at": kept[1],
    }


def turn_card(db: Session, user: User, timezone: str, claim: str | None) -> None:
    """Turns tonight's card; asking again in the same night keeps the same one."""
    claimed, claimed_ends = read_claim(claim) if claim else (None, 0)
    # Serializes turns of the same person, so two tabs cannot open two cards.
    db.scalar(select(User).where(User.id == user.id).with_for_update())
    night, ends = current_night(timezone)
    found = found_by(db, user.id)
    if of_tonight(found, night):
        return
    known = {row.card_id for row in found}
    missing = [card_id for card_id in MAJOR_IDS if card_id not in known]
    if not missing:
        raise HTTPException(409, "Every major arcana has been found")
    if claimed in missing:
        # The night began where the card was turned, and the diary does not shorten it.
        card_id, ends = claimed, max(ends, claimed_ends)
    else:
        card_id = draw_cards(missing, 1, allow_reversed=False)[0].card_id
    db.add(Encounter(user_id=user.id, card_id=card_id, night=night, ends=ends))
    db.flush()
    add(db, {"new:encounter": 1})
    db.commit()


def write_words(db: Session, user: User, card_id: str, words: str) -> Encounter:
    row = db.get(Encounter, (user.id, card_id))
    if row is None:
        raise HTTPException(404, "Card not found yet")
    row.words = words
    db.commit()
    return row


def create_portrait(db: Session, user: User) -> Reading:
    """The person is the nameless card: a reading of every night, in the order they happened."""
    db.scalar(select(User).where(User.id == user.id).with_for_update())
    existing = latest_portrait(db, user.id)
    if existing:
        return existing
    found = found_by(db, user.id)
    if len(found) < len(MAJOR_IDS):
        raise HTTPException(409, "There are still cards to find")
    reserve_usage(db, user.id, "reading")
    cards = [
        {
            "card_id": row.card_id,
            "reversed": False,
            "position": f"Noite {number}",
            "name": CARD_BY_ID[row.card_id]["name"],
            "words": row.words,
        }
        for number, row in enumerate(found, start=1)
    ]
    key = f"{PORTRAIT}-{uid()}"
    row = Reading(
        user_id=user.id,
        idempotency_key=key,
        request_hash=private_key(PORTRAIT, key),
        kind="tarot",
        question=PORTRAIT_QUESTION,
        facts={"spread": PORTRAIT, "cards": cards},
    )
    queue_reading(db, row)
    db.commit()
    return row
