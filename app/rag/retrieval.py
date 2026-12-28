from dataclasses import dataclass

from sqlalchemy import case, cast, select
from sqlalchemy.dialects.postgresql import JSONB, array
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.db.models import Chunk, KnowledgeDocument


@dataclass(frozen=True)
class Evidence:
    source_id: str
    document_version: str
    text: str
    source: str
    document_id: str
    license: str


@dataclass(frozen=True)
class RetrievalBatch:
    evidence: list[Evidence]
    mode: str


def take_turns(rows: list[Chunk], tags: list[str], limit: int) -> list[Chunk]:
    """One passage per tag at a time, so a long document cannot crowd out the other facts."""
    queues = [[row for row in rows if tag in row.tags] for tag in tags]
    chosen: dict[str, Chunk] = {}
    while any(queues) and len(chosen) < limit:
        for queue in queues:
            while queue and queue[0].id in chosen:
                queue.pop(0)
            if queue and len(chosen) < limit:
                row = queue.pop(0)
                chosen[row.id] = row
    return list(chosen.values())


def retrieve(
    db: Session,
    *,
    topic: str,
    tags: list[str],
    vector: list[float] | None = None,
    embedding_model: str | None = None,
    limit: int | None = None,
) -> RetrievalBatch:
    """Only passages about the facts of the reading; embeddings decide which come first."""
    postgres = db.bind.dialect.name == "postgresql"
    query = (
        select(Chunk)
        .join(KnowledgeDocument)
        .options(joinedload(Chunk.document))
        .where(KnowledgeDocument.topic == topic, KnowledgeDocument.active.is_(True))
    )
    if postgres:
        query = query.where(cast(Chunk.tags, JSONB).has_any(array(tags)))
    order = [KnowledgeDocument.created_at, KnowledgeDocument.id, Chunk.chunk_index]
    semantic = postgres and vector is not None and embedding_model is not None
    if semantic:
        distance = case(
            (Chunk.embedding_model == embedding_model, Chunk.embedding.cosine_distance(vector))
        )
        order.insert(0, distance.asc().nulls_last())
    rows = [row for row in db.scalars(query.order_by(*order)) if set(row.tags) & set(tags)]
    selected = take_turns(rows, tags, limit or get_settings().retrieval_limit)
    ranked = semantic and any(row.embedding_model == embedding_model for row in rows)
    mode = "hybrid" if ranked else "metadata"
    evidence = [
        Evidence(
            x.id,
            x.document.version,
            x.content,
            x.document.source,
            x.document_id,
            x.document.license,
        )
        for x in selected
    ]
    return RetrievalBatch(evidence, mode)


def search(db: Session, **kwargs) -> list[Evidence]:
    return retrieve(db, **kwargs).evidence
