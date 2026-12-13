"""Central configuration.

Every tunable limit lives here so it can be explained in one place and overridden from `.env`.
Settings are read lazily via `get_settings()` (cached); tests call `get_settings.cache_clear()`
after changing environment variables.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """All environment-driven settings, with safe defaults (fixtures only, no network)."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- LLMs ---
    google_api_key: str = ""
    # Flash-Lite is enough for this agent: the LLM only does short judgement/extraction/prose
    # tasks and never produces numbers (those are computed and guarded in code). Full Flash is
    # slower and hits free-tier 429s quickly. (gemini-2.5-flash is closed to new keys: 404.)
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_fallback_model: str = ""  # optional 2nd Gemini model before Groq, e.g. gemini-3.5-flash
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"  # llama-3.3-70b-versatile was retired from Groq
    llm_timeout_s: float = 60.0
    # "auto" = Gemini -> Groq -> heuristics; "heuristic" = never call an LLM (offline demo/tests)
    llm_mode: str = "auto"

    # --- Jobs data ---
    jobs_sources: str = "fixture"  # ordered fallback chain, comma separated (e.g. jooble,adzuna,fixture)
    adzuna_app_id: str = ""  # Adzuna fallback provider (developer.adzuna.com); both are needed
    adzuna_app_key: str = ""
    allow_live_api: bool = False
    daily_api_cap: int = 60
    run_live_call_cap: int = 8
    http_timeout_s: float = 15.0
    max_retries: int = 2  # retries AFTER the first attempt, only for 5xx/timeouts
    backoff_base_s: float = 1.0
    cache_dir: Path = BACKEND_DIR / ".cache"
    fixtures_dir: Path = BACKEND_DIR / "fixtures"

    # --- Per-run search limits (PLAN.md budget rules) ---
    max_pages_per_search: int = 2
    max_title_variants: int = 3
    max_broaden_retries: int = 2
    max_clarify_rounds: int = 2
    min_relevant_postings: int = 15
    batch_size: int = 100  # postings per analyse_batch branch
    batch_threshold: int = 200  # only split into batches above this many postings

    # --- Persistence ---
    checkpointer: str = "memory"  # memory | sqlite
    store: str = "sqlite"  # memory | sqlite (sqlite = preferences survive restarts)
    sqlite_path: Path = Field(default=BACKEND_DIR / ".cache" / "checkpoints.sqlite")
    store_sqlite_path: Path = Field(default=BACKEND_DIR / ".cache" / "store.sqlite")
    user_id: str = "default"

    # --- Server ---
    frontend_origin: str = "http://localhost:5173"  # comma-separated list allowed
    frontend_origin_regex: str = ""  # e.g. https://talent-scout-.*\.vercel\.app for Vercel preview URLs

    @property
    def source_chain(self) -> list[str]:
        """JOBS_SOURCES parsed into an ordered list of provider names."""
        return [s.strip().lower() for s in self.jobs_sources.split(",") if s.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings (cached)."""
    return Settings()
