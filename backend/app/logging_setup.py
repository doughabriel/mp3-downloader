"""Application logging with rotation.

Writes to ``logs/app.log`` and keeps a bounded history. Rotates when the
current file exceeds ``max_bytes``; at most ``backup_count`` old files are
retained.
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

_LOGGER_NAME = "mp3_downloader"


def configure_logging(log_dir: Path) -> logging.Logger:
    """Return the shared application logger, creating it idempotently."""
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(_LOGGER_NAME)
    if getattr(logger, "_configured", False):
        return logger

    logger.setLevel(logging.INFO)
    logger.propagate = False

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s - %(message)s")

    file_handler = RotatingFileHandler(
        log_dir / "app.log",
        maxBytes=2_000_000,  # 2 MB per file
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(fmt)
    logger.addHandler(console_handler)

    logger._configured = True  # type: ignore[attr-defined]
    return logger


def get_logger() -> logging.Logger:
    return logging.getLogger(_LOGGER_NAME)
