from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.db.models import Chunk
from app.rag.documents import get_or_create_document
from app.rag.ingestion.chunking import split_text


class SectionInput(BaseModel):
    """Part of a document about one subject, found only by its own tags."""

    heading: str = Field(default="", max_length=200)
    tags: list[str] = Field(min_length=1, max_length=30)
    text: str = Field(min_length=20, max_length=100000)


class DocumentInput(BaseModel):
    source: str = Field(min_length=1, max_length=500)
    version: str = Field(min_length=1, max_length=30)
    license: str = Field(min_length=1, max_length=80)
    topic: str = Field(pattern="^(tarot|astrology)$")
    tags: list[str] = Field(default_factory=list, max_length=30)
    text: str | None = Field(default=None, min_length=20, max_length=100000)
    sections: list[SectionInput] = Field(default_factory=list, max_length=500)

    @model_validator(mode="after")
    def text_or_sections(self):
        if bool(self.text) == bool(self.sections):
            raise ValueError("Provide either text with tags, or sections")
        if bool(self.text) != bool(self.tags):
            raise ValueError("tags belong to text; sections carry their own tags")
        return self


def ingest(db: Session, body: DocumentInput) -> int:
    sections = body.sections or [SectionInput(tags=body.tags, text=body.text)]
    entries = [
        {"content": content, "tags": section.tags}
        for section in sections
        for content in split_text(section.text, heading=section.heading)
    ]
    document, created = get_or_create_document(
        db,
        source=body.source,
        version=body.version,
        license=body.license,
        topic=body.topic,
        entries=entries,
    )
    if created:
        db.add_all(
            Chunk(
                id=f"doc:{document.id}:{index}",
                document_id=document.id,
                chunk_index=index,
                tags=entry["tags"],
                content=entry["content"],
            )
            for index, entry in enumerate(entries)
        )
    db.commit()
    return len(entries)
