"""Cleans free text typed by visitors before it is stored or sent to a model."""

import unicodedata


def clean_text(value: str) -> str:
    """Removes control and invisible characters, often used to hide instructions."""
    normal = unicodedata.normalize("NFKC", value.replace("\r\n", "\n"))
    visible = (
        c for c in normal if c in "\n\t" or unicodedata.category(c) not in {"Cc", "Cf", "Co", "Cs"}
    )
    return "".join(visible).strip()
