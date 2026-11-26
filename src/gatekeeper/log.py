"""Logging setup (SPEC §12). One `gatekeeper` logger: console (INFO) and data/logs file (DEBUG).

Every stage logs progress so a long run is never silent. Logs carry no secrets: keys and
tokens are never passed to a log call.
"""

from __future__ import annotations

import logging
from pathlib import Path

LOGGER_NAME = "gatekeeper"
_FORMAT = "%(asctime)s %(levelname)-5s %(name)s | %(message)s"


def configure(log_dir: str | Path, *, level: int = logging.INFO) -> logging.Logger:
    """Idempotent: safe to call from every entry point. File captures DEBUG for later review."""
    log = logging.getLogger(LOGGER_NAME)
    if getattr(log, "_configured", False):
        return log
    log.setLevel(logging.DEBUG)
    console = logging.StreamHandler()
    console.setLevel(level)
    console.setFormatter(logging.Formatter(_FORMAT, datefmt="%H:%M:%S"))
    log.addHandler(console)
    path = Path(log_dir)
    path.mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(path / "gatekeeper.log", encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(_FORMAT))
    log.addHandler(file_handler)
    log.propagate = False
    log._configured = True  # type: ignore[attr-defined]
    return log


def get(name: str) -> logging.Logger:
    return logging.getLogger(f"{LOGGER_NAME}.{name}")
