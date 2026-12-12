"""Long-term memory: a LangGraph Store that remembers user preferences ACROSS runs.

Checkpointer = memory of one thread (one run). Store = memory shared by all of a user's
threads. We keep one item per user:

    namespace ("preferences", <user_id>), key "default" -> {"currency": "INR", "country": "IN"}

`intake` reads it to fill in anything the new request leaves out (e.g. report in INR), and
writes back whatever the user stated explicitly, so the next run remembers it.

STORE=sqlite (default) persists to STORE_SQLITE_PATH so preferences survive CLI restarts;
STORE=memory keeps them for the life of the process (API server, tests).
"""

from __future__ import annotations

import sqlite3
from typing import Any

from langgraph.store.base import BaseStore
from langgraph.store.memory import InMemoryStore

from app.checkpoint import resolve_path
from app.config import get_settings

PREF_KEY = "default"
REMEMBERED_FIELDS = ("currency", "country")


def make_store(kind: str | None = None) -> BaseStore:
    """Build the configured Store."""
    s = get_settings()
    kind = (kind or s.store).lower()
    if kind == "sqlite":
        from langgraph.store.sqlite import SqliteStore

        path = resolve_path(s.store_sqlite_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        store = SqliteStore(sqlite3.connect(str(path), check_same_thread=False, isolation_level=None))
        store.setup()
        return store
    return InMemoryStore()


def _ns(user_id: str) -> tuple[str, str]:
    return ("preferences", user_id or "default")


def load_preferences(store: BaseStore | None, user_id: str) -> dict[str, Any]:
    """Remembered preferences for a user ({} if none or no store)."""
    if store is None:
        return {}
    item = store.get(_ns(user_id), PREF_KEY)
    return dict(item.value) if item else {}


def save_preferences(store: BaseStore | None, user_id: str, updates: dict[str, Any]) -> dict[str, Any]:
    """Merge explicit preferences into the user's stored ones; returns the merged dict."""
    if store is None:
        return {}
    current = load_preferences(store, user_id)
    clean = {k: v for k, v in updates.items() if k in REMEMBERED_FIELDS and v}
    if clean and any(current.get(k) != v for k, v in clean.items()):
        current.update(clean)
        store.put(_ns(user_id), PREF_KEY, current)
    return current
