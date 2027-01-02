"""Calls the press, the program in Node that draws the frames."""

import json
import logging
import subprocess
import threading
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from app.core.config import get_settings
from app.modules.sky.natal import natal_art
from app.modules.sky.schemas import Natal, Recipe

logger = logging.getLogger(__name__)
# Sides of the paper of series A, whose proportion the preview has too.
A4, A3 = (2480, 3508), (3508, 4961)


@dataclass(frozen=True)
class File:
    """One of the files that come with an order, in pixels at 300 dots per inch."""

    size: tuple[int, int]
    format: Literal["png", "pdf", "jpeg"]

    @property
    def media_type(self) -> str:
        return "application/pdf" if self.format == "pdf" else f"image/{self.format}"


FILES = {
    "a4-pdf": File(A4, "pdf"), "a4-png": File(A4, "png"),
    "a3-pdf": File(A3, "pdf"), "a3-png": File(A3, "png"),
    "story": File((1080, 1920), "jpeg"),
}
DPI = 300


class PressFailure(Exception):
    """The press is busy or could not draw."""


@lru_cache
def _room() -> threading.BoundedSemaphore:
    return threading.BoundedSemaphore(get_settings().press_slots)


def _press(recipe: Recipe, job: dict) -> bytes:
    settings = get_settings()
    art = (
        {"natal": natal_art(recipe.birth)} if isinstance(recipe, Natal)
        else {"moment": recipe.moment.isoformat()}
    )
    order = json.dumps({**job, **art, "recipe": recipe.model_dump(mode="json")})
    if not _room().acquire(timeout=settings.press_timeout_seconds):
        raise PressFailure("busy")
    try:
        done = subprocess.run(
            [settings.press_node, str(Path(settings.press_dir).resolve() / "src" / "main.ts")],
            input=order.encode(), capture_output=True, check=True,
            timeout=settings.press_timeout_seconds,
        )
    except (OSError, subprocess.SubprocessError) as error:
        # Only the kind of failure: the order has the names and the dates of a person.
        logger.error("press_failed kind=%s job=%s", type(error).__name__, job["kind"])
        raise PressFailure("failed") from None
    finally:
        _room().release()
    return done.stdout


def draw_preview(recipe: Recipe) -> bytes:
    """What anyone may see: small, and with the watermark in the pixels."""
    tall = get_settings().preview_max_side
    return _press(
        recipe, {"kind": "preview", "width": tall * A4[0] // A4[1], "height": tall}
    )


def draw_print(recipe: Recipe, file: File) -> bytes:
    """The clean file. Call it only for an order that was paid."""
    width, height = file.size
    return _press(
        recipe,
        {"kind": "print", "width": width, "height": height, "dpi": DPI, "format": file.format},
    )
