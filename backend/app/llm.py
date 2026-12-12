"""LLM access with retry + fallback model + graceful degradation.

Order of attempts for every call:
    Gemini (GEMINI_MODEL)  -- up to 2 attempts (the 2nd covers malformed/empty output)
    Groq   (GROQ_MODEL)    -- up to 2 attempts, only if GROQ_API_KEY is set
    -> if all fail, return None and the calling node uses its deterministic heuristic
       (heuristics.py) and records an "LLM fallback" note in the brief's run notes.

"Malformed output" = the structured-output parser raised, or returned None / an object that
fails Pydantic validation. Each failure is recorded so the run notes stay honest.

LLM_MODE=heuristic skips the LLMs entirely (tests, offline demos).
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any, TypeVar

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.tools import BaseTool
from pydantic import BaseModel, ValidationError

from app.config import get_settings

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)
ATTEMPTS_PER_MODEL = 2

# Tests replace this with scripted fake models: list of (name, model).
_override_models: list[tuple[str, Any]] | None = None


def set_models_for_testing(models: list[tuple[str, Any]] | None) -> None:
    """Inject fake chat models (or None to restore the real ones)."""
    global _override_models
    _override_models = models


def get_chat_models() -> list[tuple[str, BaseChatModel]]:
    """Configured models in fallback order. Empty list => heuristics only."""
    if _override_models is not None:
        return list(_override_models)
    s = get_settings()
    if s.llm_mode == "heuristic":
        return []
    models: list[tuple[str, BaseChatModel]] = []
    if s.google_api_key:
        from langchain_google_genai import ChatGoogleGenerativeAI

        models.append(
            (
                f"gemini:{s.gemini_model}",
                ChatGoogleGenerativeAI(
                    model=s.gemini_model,
                    google_api_key=s.google_api_key,
                    temperature=0,
                    timeout=s.llm_timeout_s,
                    max_retries=2,  # SDK-level retry for 429/5xx from Google
                ),
            )
        )
    if s.groq_api_key:
        from langchain_groq import ChatGroq

        models.append(
            (
                f"groq:{s.groq_model}",
                ChatGroq(model=s.groq_model, api_key=s.groq_api_key, temperature=0, timeout=s.llm_timeout_s, max_retries=2),
            )
        )
    return models


def structured_call(schema: type[T], messages: Sequence[BaseMessage], *, task: str) -> tuple[T | None, list[str]]:
    """Return (validated schema instance or None, notes describing any failures)."""
    notes: list[str] = []
    models = get_chat_models()
    if not models:
        return None, [f"{task}: no LLM configured, used deterministic fallback"]
    for name, model in models:
        runnable = model.with_structured_output(schema)
        for attempt in range(1, ATTEMPTS_PER_MODEL + 1):
            try:
                out = runnable.invoke(list(messages))
                if out is None:
                    raise ValueError("empty structured output")
                if isinstance(out, dict):
                    out = schema.model_validate(out)
                if not isinstance(out, schema):
                    raise ValueError(f"unexpected output type {type(out).__name__}")
                if notes:
                    notes.append(f"{task}: succeeded with {name} (attempt {attempt})")
                return out, notes
            except (ValidationError, ValueError) as exc:
                notes.append(f"{task}: {name} malformed output (attempt {attempt}): {str(exc)[:120]}")
            except Exception as exc:  # network, quota, auth, parser errors
                notes.append(f"{task}: {name} failed (attempt {attempt}): {type(exc).__name__}: {str(exc)[:120]}")
                log.warning("LLM call failed: %s", exc)
    notes.append(f"{task}: all LLMs failed, used deterministic fallback")
    return None, notes


def tool_call_round(
    tools: list[BaseTool], messages: Sequence[BaseMessage], *, task: str
) -> tuple[AIMessage | None, list[str]]:
    """Ask a tool-bound model for its next message (which should contain tool_calls)."""
    notes: list[str] = []
    models = get_chat_models()
    if not models:
        return None, [f"{task}: no LLM configured, used deterministic tool calls"]
    for name, model in models:
        bound = model.bind_tools(tools)
        for attempt in range(1, ATTEMPTS_PER_MODEL + 1):
            try:
                msg = bound.invoke(list(messages))
                if not isinstance(msg, AIMessage):
                    raise ValueError("not an AIMessage")
                return msg, notes
            except Exception as exc:
                notes.append(f"{task}: {name} failed (attempt {attempt}): {type(exc).__name__}: {str(exc)[:120]}")
    notes.append(f"{task}: all LLMs failed, used deterministic tool calls")
    return None, notes
