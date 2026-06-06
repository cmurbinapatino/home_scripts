"""
Logging configuration for the project.

Call setup_logging() once at application startup (in CLI main or pipeline entry point).
All other modules should call get_logger(__name__) to get a child logger.
"""

from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path

_PROJECT_LOGGER = "text_analyzer"
_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def setup_logging(
    level: str = "INFO",
    log_to_file: bool = True,
    log_file: Path | None = None,
) -> logging.Logger:
    """Configure the root project logger with console + optional rotating file handler."""
    logger = logging.getLogger(_PROJECT_LOGGER)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.handlers.clear()

    formatter = logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT)

    # Console handler
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # File handler (rotating: 5 MB per file, 3 backups)
    if log_to_file and log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            log_file,
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger


def get_logger(name: str) -> logging.Logger:
    """Return a child logger under the project namespace."""
    if name.startswith(_PROJECT_LOGGER):
        return logging.getLogger(name)
    return logging.getLogger(f"{_PROJECT_LOGGER}.{name}")
