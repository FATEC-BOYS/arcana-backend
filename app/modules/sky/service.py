"""Calls the press, the program in Node that draws the frames."""

import json
import logging
import subprocess
import threading
from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings
from app.modules.sky.schemas import Recipe

logger = logging.getLogger(__name__)
# The file for the wall: 30 by 40 centimetres, at 300 dots per inch.
PRINT = {"width": 3543, "dpi": 300}


class PressFailure(Exception):
    """The press is busy or could not draw."""


@lru_cache
def _room() -> threading.BoundedSemaphore:
    return threading.BoundedSemaphore(get_settings().press_slots)


def _press(recipe: Recipe, job: dict) -> bytes:
    settings = get_settings()
    order = json.dumps(
        {**job, "recipe": recipe.model_dump(mode="json"), "moment": recipe.moment.isoformat()}
    )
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
    return _press(recipe, {"kind": "preview", "side": get_settings().preview_max_side})


def draw_print(recipe: Recipe) -> bytes:
    """The clean file. Call it only for an order that was paid."""
    return _press(recipe, {"kind": "print", **PRINT})
