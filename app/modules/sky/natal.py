"""Turns the calculated chart into what the press draws. Nothing astrological is decided there."""

from app.modules.astrology.schemas import BirthInput
from app.modules.astrology.service import calculate_natal

# The angles that are drawn, and whether each one pulls the two planets apart.
TENSE = {
    "conjunction": False, "sextile": False, "trine": False, "square": True, "opposition": True,
}
# Without the hour the planets are those of noon: the longest wait until the end of that day, which
# has one hour more when the clock is set back.
FAR_FROM_NOON = 13 / 24


def natal_art(birth: BirthInput) -> dict:
    chart = calculate_natal(birth)
    planets = chart["planets"]
    bodies = [
        {
            "key": key,
            "longitude": planet["abs_pos"],
            "retrograde": bool(planet["retrograde"]),
            # Degrees that the planet may be away from where it is drawn.
            "drift": 0 if chart["birth_time_known"] else abs(planet["speed"]) * FAR_FROM_NOON,
        }
        for key, planet in planets.items()
    ]
    pairs = [(a["p1_name"].lower(), a["p2_name"].lower(), a["aspect"]) for a in chart["aspects"]]
    return {
        "bodies": bodies,
        "cusps": [house["abs_pos"] for house in chart["houses"].values()],
        "threads": [
            {"from": one, "to": other, "tense": TENSE[aspect]}
            for one, other, aspect in pairs
            if aspect in TENSE and one in planets and other in planets
        ],
    }
