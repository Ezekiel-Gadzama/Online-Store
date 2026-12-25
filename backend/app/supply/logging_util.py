"""Append-only supply fulfillment log. Never write card numbers or passwords."""
from __future__ import annotations

import logging
from pathlib import Path

from app.config import settings

_LOGGER: logging.Logger | None = None


def get_logger() -> logging.Logger:
    global _LOGGER
    if _LOGGER is not None:
        return _LOGGER
    log = logging.getLogger("supply_fulfillment")
    log.setLevel(logging.INFO)
    if not log.handlers:
        path = Path(settings.SUPPLY_LOG_PATH)
        if not path.is_absolute():
            path = Path(__file__).resolve().parents[2] / path
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(path, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(handler)
    _LOGGER = log
    return log


def log_event(message: str) -> None:
    get_logger().info(message)
