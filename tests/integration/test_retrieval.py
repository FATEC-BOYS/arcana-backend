from sqlalchemy.orm import Session

from app.db.session import get_engine
from app.modules.cards.catalog import CARDS, TEXTS
from app.rag.evidence import evidence_tags
from app.rag.ingestion.service import DocumentInput, ingest
from app.rag.retrieval import search

SKY = {
    "sun": "Can", "moon": "Ari", "mercury": "Leo", "venus": "Gem", "mars": "Tau",
    "jupiter": "Can", "saturn": "Cap", "uranus": "Cap", "neptune": "Cap", "pluto": "Sco",
}


def test_every_card_has_every_facet():
    assert set(TEXTS) == {card["id"] for card in CARDS}
    facets = ("upright", "reversed", "love", "work", "self")
    texts = [card[facet] for card in TEXTS.values() for facet in facets]
    assert all(set(card) == {*facets, "keywords"} for card in TEXTS.values())
    assert all(len(set(card["keywords"])) == 3 for card in TEXTS.values())
    assert len({tuple(sorted(card["keywords"])) for card in TEXTS.values()}) == 78
    assert len(set(texts)) == len(texts) == 78 * 5


def test_chart_only_brings_its_own_placements(client):
    facts = {
        "birth_time_known": True,
        "planets": {
            name: {"sign": sign, "house": "Fourth_House" if name == "sun" else "Tenth_House"}
            for name, sign in SKY.items()
        },
        "houses": {"first_house": {"sign": "Vir"}},
        "aspects": [{"aspect": "square"}, {"aspect": "square"}],
    }
    with Session(get_engine()) as db:
        found = {x.source_id for x in search(
            db, topic="astrology", tags=evidence_tags("astrology", facts)
        )}
        unknown = {x.source_id for x in search(
            db, topic="astrology",
            tags=evidence_tags("astrology", {**facts, "birth_time_known": False}),
        )}
    placements = {f"seed-v3:astro:{name}:{sign}" for name, sign in SKY.items()}
    assert found == placements | {
        "seed-v3:ascendant:Vir", "seed-v3:house:4", "seed-v3:house:10", "seed-v3:aspect:square",
    }
    assert unknown == placements


def test_cards_bring_their_orientation_and_a_long_document_does_not_crowd_them_out(client):
    book = DocumentInput(
        source="Livro de teste", version="1", license="CC0", topic="tarot",
        sections=[
            {"heading": "O Louco", "tags": ["major-00"], "text": "Uma frase longa do livro. " * 900},
            {"heading": "O Mundo", "tags": ["major-21"], "text": "Outra carta, que não saiu hoje."},
        ],
    )
    cards = [
        {"card_id": "major-00", "reversed": True},
        {"card_id": "cups-two", "reversed": False},
    ]
    with Session(get_engine()) as db:
        assert ingest(db, book) > 15
        found = search(
            db, topic="tarot", tags=evidence_tags("tarot", {"cards": cards}), limit=8
        )
    ids = [x.source_id for x in found]
    assert ids[:2] == ["seed-v3:tarot:major-00:reversed", "seed-v3:tarot:cups-two:upright"]
    assert {"seed-v3:tarot:cups-two:love", "seed-v3:tarot:cups-two:work"} <= set(ids)
    assert len(ids) == 8 and not any("O Mundo" in x.text for x in found)
