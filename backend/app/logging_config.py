"""Structured server-side logging setup (outside pure benchmark engine)."""

from __future__ import annotations

import logging
import os

_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"


def configure_logging() -> logging.Logger:
    """Configure deterministic key-value console logging controlled via INNOVEDAM_LOG_LEVEL."""
    level_name = os.environ.get("INNOVEDAM_LOG_LEVEL", "INFO").strip().upper() or "INFO"
    level = getattr(logging, level_name, logging.INFO)

    root = logging.getLogger("innovedam")
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(_LOG_FORMAT, datefmt="%Y-%m-%dT%H:%M:%SZ"))
        root.addHandler(handler)
    root.setLevel(level)
    root.propagate = True
    return root
