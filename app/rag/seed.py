import json
from pathlib import Path

from sqlalchemy.orm import Session

from app.db.models import Chunk
from app.modules.cards.catalog import CARDS
from app.rag.documents import get_or_create_document
from app.rag.evidence import (
    ascendant_tag,
    aspect_tag,
    house_tag,
    orientation_tag,
    placement_tag,
)

CORPUS = Path(__file__).parent / "corpus"
TAROT = json.loads((CORPUS / "tarot.json").read_text(encoding="utf-8"))
ASTROLOGY = json.loads((CORPUS / "astrology.json").read_text(encoding="utf-8"))
PLANETS, SIGNS = ASTROLOGY["planets"], ASTROLOGY["signs"]
SEED_VERSION = "3"


def tarot_entries() -> list[dict]:
    entries = []
    for card in CARDS:
        id_, name, text = card["id"], card["name"], TAROT[card["id"]]
        facets = {
            "upright": (orientation_tag(id_, False), f"{name}, na posição normal: "),
            "reversed": (orientation_tag(id_, True), f"{name}, na posição invertida: "),
            "love": (id_, f"{name}, em amor e vínculos: "),
            "work": (id_, f"{name}, em trabalho e recursos: "),
            "self": (id_, f"{name}, pergunta para refletir: "),
        }
        entries += [
            dict(id=f"tarot:{id_}:{facet}", tags=[tag], content=intro + text[facet])
            for facet, (tag, intro) in facets.items()
        ]
    return entries


def astrology_entries() -> list[dict]:
    entries = [
        dict(
            id=f"astro:{planet}:{sign}",
            tags=[placement_tag(planet, sign)],
            content=f"{p['name']} em {s['name']}. {p['name']} fala de {p['theme']}. "
            f"Em {s['name']}, esse tema ganha um tom {s['style']}; pede atenção a {s['care']}. "
            f"Pergunta para refletir: {p['question']} "
            "É linguagem simbólica, não determina personalidade nem futuro.",
        )
        for planet, p in PLANETS.items()
        for sign, s in SIGNS.items()
    ]
    entries += [
        dict(
            id=f"ascendant:{sign}",
            tags=[ascendant_tag(sign)],
            content=f"Ascendente em {s['name']}: o jeito de chegar e de ser percebido ganha um tom "
            f"{s['style']}; pede atenção a {s['care']}. Só vale com horário de nascimento confiável.",
        )
        for sign, s in SIGNS.items()
    ]
    entries += [
        dict(
            id=f"house:{number}",
            tags=[house_tag(int(number))],
            content=f"Casa {number}: {house['theme']}. Pergunta para refletir: {house['question']} "
            "Só vale com horário de nascimento confiável.",
        )
        for number, house in ASTROLOGY["houses"].items()
    ]
    entries += [
        dict(
            id=f"aspect:{aspect}",
            tags=[aspect_tag(aspect)],
            content=f"Aspecto {aspect}: {text} Não determina acontecimentos.",
        )
        for aspect, text in ASTROLOGY["aspects"].items()
    ]
    return entries


def seed_knowledge(db: Session):
    for topic, entries in (("tarot", tarot_entries()), ("astrology", astrology_entries())):
        document, created = get_or_create_document(
            db,
            source="Arcana: acervo introdutório autoral",
            topic=topic,
            version=SEED_VERSION,
            license="AGPL-3.0-or-later",
            entries=entries,
        )
        if created:
            db.add_all(
                Chunk(
                    id=f"seed-v{SEED_VERSION}:" + entry["id"],
                    document_id=document.id,
                    chunk_index=index,
                    tags=entry["tags"],
                    content=entry["content"],
                )
                for index, entry in enumerate(entries)
            )
    db.commit()
