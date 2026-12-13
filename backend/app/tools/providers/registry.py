"""Provider registry: name -> class, and the ordered fallback chain from JOBS_SOURCES.

To add a provider, add ONE line to PROVIDERS (see template.py).
"""

from __future__ import annotations

from app.config import get_settings
from app.tools.providers.adzuna import AdzunaProvider
from app.tools.providers.base import JobProvider
from app.tools.providers.fixture import FixtureProvider
from app.tools.providers.jooble import JoobleProvider
from app.tools.providers.template import TemplateProvider

PROVIDERS: dict[str, type[JobProvider]] = {
    "jooble": JoobleProvider,
    "adzuna": AdzunaProvider,  # added with this one line + providers/adzuna.py
    "fixture": FixtureProvider,
    "template": TemplateProvider,
}


def get_provider(name: str) -> JobProvider:
    """Instantiate a provider by name. Raises KeyError with the valid names if unknown."""
    try:
        return PROVIDERS[name.strip().lower()]()
    except KeyError:
        raise KeyError(f"Unknown jobs provider '{name}'. Known: {', '.join(PROVIDERS)}") from None


def get_provider_chain(names: list[str] | None = None) -> list[JobProvider]:
    """Ordered fallback chain, e.g. JOBS_SOURCES=jooble,adzuna,fixture -> [Jooble, Adzuna, Fixture].

    Unknown names are skipped so a typo never crashes a run. Fixtures are NOT appended
    automatically: mixing synthetic data into a live brief must be an explicit choice
    (JOBS_SOURCES=jooble,fixture), and every fixture posting is labelled source="fixture".
    An empty chain falls back to fixtures so the app still runs out of the box.
    """
    names = names if names is not None else get_settings().source_chain
    chain = [PROVIDERS[n]() for n in names if n in PROVIDERS]
    return chain or [FixtureProvider()]
