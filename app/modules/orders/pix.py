"""Static Pix code (BR Code), as in the manual of the Central Bank of Brazil."""

import re
import unicodedata

GUI = "br.gov.bcb.pix"
NAME_SIZE, CITY_SIZE, TXID_SIZE = 25, 15, 25


def _field(number: str, value: str) -> str:
    return f"{number}{len(value):02d}{value}"


def _plain(text: str, size: int) -> str:
    """Letters without accents, in the size that every bank accepts."""
    ascii_text = unicodedata.normalize("NFD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9 .\-]+", " ", ascii_text).strip()[:size].strip()


def crc16(text: str) -> str:
    """CRC-16/CCITT-FALSE."""
    crc = 0xFFFF
    for byte in text.encode():
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021 if crc & 0x8000 else crc << 1) & 0xFFFF
    return f"{crc:04X}"


def pix_code(key: str, name: str, city: str, txid: str, cents: int | None = None) -> str:
    code = (
        _field("00", "01")
        + _field("26", _field("00", GUI) + _field("01", key))
        + _field("52", "0000")
        + _field("53", "986")
        + (_field("54", f"{cents // 100}.{cents % 100:02d}") if cents is not None else "")
        + _field("58", "BR")
        + _field("59", _plain(name, NAME_SIZE))
        + _field("60", _plain(city, CITY_SIZE))
        + _field("62", _field("05", txid[:TXID_SIZE]))
        + "6304"
    )
    return code + crc16(code)
