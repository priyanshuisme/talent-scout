"""Shared test setup.

Guarantees for every test:
- NO network: socket connections are blocked, so any accidental live call fails loudly.
- Fixture-only, no live API, no LLM keys (heuristic LLM mode), regardless of backend/.env.
- A temporary cache dir, so the real daily budget file and response cache are never touched.
"""

from __future__ import annotations

import socket

import pytest

from app.config import get_settings


class NetworkBlocked(RuntimeError):
    pass


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    def guard(*args, **kwargs):
        raise NetworkBlocked("Network access attempted during tests")

    monkeypatch.setattr(socket.socket, "connect", guard)
    monkeypatch.setattr(socket, "create_connection", guard)


@pytest.fixture(autouse=True)
def _isolated_settings(monkeypatch, tmp_path):
    env = {
        "JOBS_SOURCES": "fixture",
        "ALLOW_LIVE_API": "0",
        "LLM_MODE": "heuristic",
        "GOOGLE_API_KEY": "",
        "GROQ_API_KEY": "",
        "JOOBLE_KEY_US": "",
        "JOOBLE_KEY_IN": "",
        "JOOBLE_API_KEY": "",
        "ADZUNA_APP_ID": "",
        "ADZUNA_APP_KEY": "",
        "CACHE_DIR": str(tmp_path / "cache"),
        "CHECKPOINTER": "memory",
        "STORE": "memory",
        "BACKOFF_BASE_S": "0",
        "DAILY_API_CAP": "60",
        "RUN_LIVE_CALL_CAP": "8",
    }
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
