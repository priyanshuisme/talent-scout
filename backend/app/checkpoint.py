"""Checkpointer factory: short-term memory of ONE run (thread), required for interrupt/resume.

CHECKPOINTER=memory -> InMemorySaver (a.k.a. MemorySaver): fast, lost on restart. Default.
CHECKPOINTER=sqlite -> SqliteSaver at SQLITE_PATH: survives restarts, so a run paused in one
                       process can be resumed from another with the same thread_id.
Swapping is a config change only; the graph code is identical.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver

from app.config import BACKEND_DIR, get_settings


def resolve_path(path: Path) -> Path:
    """Relative paths in .env are relative to backend/, not the current directory."""
    return path if path.is_absolute() else BACKEND_DIR / path


def make_checkpointer(kind: str | None = None) -> BaseCheckpointSaver:
    """Build the configured checkpointer."""
    s = get_settings()
    kind = (kind or s.checkpointer).lower()
    if kind == "sqlite":
        from langgraph.checkpoint.sqlite import SqliteSaver

        path = resolve_path(s.sqlite_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        # check_same_thread=False: the API runs graph steps in worker threads.
        saver = SqliteSaver(sqlite3.connect(str(path), check_same_thread=False))
        saver.setup()
        return saver
    return InMemorySaver()
