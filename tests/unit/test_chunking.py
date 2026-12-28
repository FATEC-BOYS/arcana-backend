import pytest
from pydantic import ValidationError

from app.rag.ingestion.chunking import split_text
from app.rag.ingestion.service import DocumentInput


def test_passages_end_at_sentences_and_overlap_inside_a_paragraph():
    sentences = [f"Esta é a frase de número {i} do capítulo." for i in range(60)]
    chunks = split_text(" ".join(sentences), heading="O Louco", limit=300)
    assert len(chunks) > 5
    for chunk in chunks:
        assert len(chunk) <= 300
        assert chunk.startswith("O Louco\n") and chunk.endswith(".")
    for before, after in zip(chunks, chunks[1:], strict=False):
        last = "Esta" + before.rsplit("Esta", 1)[1]
        assert last in after
    assert all(any(sentence in chunk for chunk in chunks) for sentence in sentences)


def test_paragraphs_do_not_share_sentences():
    first, second = "Um tema inteiro aqui. " * 6, "Outro assunto começa. " * 6
    chunks = split_text(f"{first}\n\n{second}", limit=140)
    assert not any("tema" in chunk and "assunto" in chunk for chunk in chunks)


def test_text_without_punctuation_is_cut_between_words():
    chunks = split_text("palavra " * 100, limit=90)
    assert all(len(chunk) <= 90 and set(chunk.split()) == {"palavra"} for chunk in chunks)
    assert sum(len(chunk.split()) for chunk in chunks) == 100


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"text": "Um texto sem nenhuma etiqueta."},
        {"tags": ["major-00"], "sections": [{"tags": ["a"], "text": "Texto de uma seção."}]},
    ],
)
def test_document_needs_text_with_tags_or_sections(body):
    with pytest.raises(ValidationError):
        DocumentInput(source="Livro", version="1", license="CC0", topic="tarot", **body)
