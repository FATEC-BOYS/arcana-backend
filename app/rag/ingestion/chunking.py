"""Splits text into passages without breaking sentences."""

import re

MAX_CHARS = 1200
SENTENCE_END = re.compile(r"(?<=[.!?…])[\"'”’)\]]*\s+(?=[\"'“‘(\[]?[A-ZÀ-Ý0-9])")


def _pieces(text: str, limit: int) -> list[tuple[str, bool]]:
    """Sentences, each marked when it opens a paragraph; longer ones are cut between words."""
    pieces = []
    for paragraph in re.split(r"\n\s*\n", text):
        opens = True
        for sentence in SENTENCE_END.split(" ".join(paragraph.split())):
            while len(sentence) > limit:
                cut = sentence.rfind(" ", 0, limit + 1)
                cut = cut if cut > 0 else limit
                pieces.append((sentence[:cut], opens))
                sentence, opens = sentence[cut:].strip(), False
            if sentence:
                pieces.append((sentence, opens))
                opens = False
    return pieces


def split_text(text: str, *, heading: str = "", limit: int = MAX_CHARS) -> list[str]:
    """Each passage repeats the heading and, inside a paragraph, the last sentence before it."""
    prefix = f"{heading.strip()}\n" if heading.strip() else ""
    room = limit - len(prefix)
    chunks: list[str] = []
    current: list[tuple[str, bool]] = []

    def render(items):
        return "".join(
            ("\n\n" if opens else " ") * bool(i) + piece for i, (piece, opens) in enumerate(items)
        )

    for piece in _pieces(text, room):
        if current and len(render([*current, piece])) > room:
            chunks.append(prefix + render(current))
            overlap = [current[-1]] if not piece[1] and len(current) > 1 else []
            current = overlap if len(render([*overlap, piece])) <= room else []
        current.append(piece)
    if current:
        chunks.append(prefix + render(current))
    return chunks
