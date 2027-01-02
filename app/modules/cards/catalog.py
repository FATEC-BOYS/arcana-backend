"""The 78 cards and their original texts. No third-party deck artwork is distributed."""

import json
from pathlib import Path

# The same texts sustain the readings (app/rag/seed.py) and the deck shown to the person.
TEXTS = json.loads(
    (Path(__file__).parents[2] / "rag" / "corpus" / "tarot.json").read_text(encoding="utf-8")
)

MAJORS = [
    "O Louco",
    "O Mago",
    "A Sacerdotisa",
    "A Imperatriz",
    "O Imperador",
    "O Hierofante",
    "Os Enamorados",
    "O Carro",
    "A Força",
    "O Eremita",
    "A Roda da Fortuna",
    "A Justiça",
    "O Enforcado",
    "A Morte",
    "A Temperança",
    "O Diabo",
    "A Torre",
    "A Estrela",
    "A Lua",
    "O Sol",
    "O Julgamento",
    "O Mundo",
]
SUITS = {"wands": "Paus", "cups": "Copas", "swords": "Espadas", "pentacles": "Ouros"}
RANKS = {
    "ace": "Ás",
    "two": "Dois",
    "three": "Três",
    "four": "Quatro",
    "five": "Cinco",
    "six": "Seis",
    "seven": "Sete",
    "eight": "Oito",
    "nine": "Nove",
    "ten": "Dez",
    "page": "Pajem",
    "knight": "Cavaleiro",
    "queen": "Rainha",
    "king": "Rei",
}


def _card(id_: str, name: str, suit: str | None) -> dict:
    text = TEXTS[id_]
    return dict(
        id=id_,
        name=name,
        arcana="minor" if suit else "major",
        suit=suit,
        keywords=text["keywords"],
        meaning=text["upright"],
        reversed=text["reversed"],
        love=text["love"],
        work=text["work"],
        question=text["self"],
    )


CARDS = [_card(f"major-{i:02d}", name, None) for i, name in enumerate(MAJORS)] + [
    _card(f"{suit}-{rank}", f"{name} de {pt}", suit)
    for suit, pt in SUITS.items()
    for rank, name in RANKS.items()
]
CARD_BY_ID = {card["id"]: card for card in CARDS}
