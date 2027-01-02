"""Run from repository root: python -m scripts.manage seed|embed|ingest FILE|forget-phone EMAIL."""

import argparse
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.ai.providers.openai_provider import OpenAIProvider
from app.db.models import Chunk, KnowledgeDocument, SecondFactor, User
from app.db.session import get_engine
from app.rag.ingestion.service import DocumentInput, ingest
from app.rag.seed import seed_knowledge


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["seed", "embed", "ingest", "forget-phone"])
    parser.add_argument("file", nargs="?")
    args = parser.parse_args()
    with Session(get_engine()) as db:
        if args.action == "seed":
            seed_knowledge(db)
            print("Original introductory corpus seeded")
        elif args.action == "ingest":
            if not args.file:
                parser.error("ingest requires a JSON file")
            print(
                "Chunks:",
                ingest(db, DocumentInput.model_validate_json(Path(args.file).read_text())),
            )
        elif args.action == "forget-phone":
            if not args.file:
                parser.error("forget-phone requires the e-mail of the account")
            owner = select(User.id).where(User.email == args.file.strip().lower())
            gone = db.execute(delete(SecondFactor).where(SecondFactor.user_id.in_(owner)))
            db.commit()
            print("Phones forgotten:", gone.rowcount)
        else:
            provider = OpenAIProvider()
            rows = list(
                db.scalars(
                    select(Chunk)
                    .join(KnowledgeDocument)
                    .where(
                        KnowledgeDocument.active.is_(True),
                        (Chunk.embedding.is_(None))
                        | (Chunk.embedding_model.is_(None))
                        | (Chunk.embedding_model != provider.embedding_model),
                    )
                )
            )
            for row in rows:
                row.embedding = provider.embed(row.content)
                row.embedding_model = provider.embedding_model
                db.commit()
            print("Embedded chunks:", len(rows))


if __name__ == "__main__":
    main()
