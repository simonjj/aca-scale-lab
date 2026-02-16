"""Logging utilities for the CLI and orchestrator."""

from __future__ import annotations

import logging
from logging import Logger
from typing import Optional

_DEFAULT_LOG_LEVEL = logging.INFO


def configure_logging(level: int = _DEFAULT_LOG_LEVEL) -> Logger:
    """Configure root logger with a consistent format and level."""
    logger = logging.getLogger("aca_perf")
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        logger.propagate = False
    logger.setLevel(level)
    return logger


def get_logger(name: Optional[str] = None) -> Logger:
    """Return a child logger with the shared configuration."""
    root = configure_logging()
    return root.getChild(name) if name else root
