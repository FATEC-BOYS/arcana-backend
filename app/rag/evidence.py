"""Tags that link the facts of a reading to the passages that explain them.

A tag names one whole fact ("sun:Can"), never its parts. With separate "sun" and "Can" tags,
a chart with the Sun in Cancer and the Moon in Aries would also match the Moon in Cancer.
"""

from app.modules.astrology.service import HOUSES

# Passages that support any reading of their topic.
GENERAL = "general"


def orientation_tag(card_id: str, is_reversed: bool) -> str:
    return f"{card_id}:{'reversed' if is_reversed else 'upright'}"


def placement_tag(planet: str, sign: str) -> str:
    return f"{planet}:{sign}"


def ascendant_tag(sign: str) -> str:
    return f"ascendant:{sign}"


def house_tag(number: int) -> str:
    return f"house-{number}"


def aspect_tag(name: str) -> str:
    return f"aspect-{name}"


def evidence_tags(kind: str, facts: dict) -> list[str]:
    """Most important first: retrieval gives every tag a turn in this order."""
    if kind == "tarot":
        cards = facts["cards"]
        tags = [orientation_tag(card["card_id"], card["reversed"]) for card in cards]
        return [*tags, *(card["card_id"] for card in cards), GENERAL]
    planets = facts["planets"]
    tags = [placement_tag(name, planet["sign"]) for name, planet in planets.items()]
    if facts.get("birth_time_known", True):
        ascendant = facts.get("houses", {}).get("first_house")
        if ascendant:
            tags.append(ascendant_tag(ascendant["sign"]))
        occupied = {planet.get("house") for planet in planets.values()}
        tags += [
            house_tag(i) for i, name in enumerate(HOUSES, start=1) if name.title() in occupied
        ]
        tags += [aspect_tag(aspect["aspect"]) for aspect in facts.get("aspects", [])]
    return [*dict.fromkeys(tags), GENERAL]
