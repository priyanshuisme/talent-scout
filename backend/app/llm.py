"""LLM access with retry + fallback model + graceful degradation.

Order of attempts for every call:
    Gemini (GEMINI_MODEL, default gemini-3.5-flash-lite) -- up to 2 attempts (2nd covers malformed output)
    Gemini (GEMINI_FALLBACK_MODEL)  -- optional, up to 2 attempts
    Groq   (GROQ_MODEL, default openai/gpt-oss-120b) -- up to 2 attempts, only if GROQ_API_KEY is set
    -> if all fail, return None and the calling node uses its deterministic heuristic
       (heuristics.py) and records an "LLM fallback" note in the brief's run notes.

"Malformed output" = the structured-output parser raised, or returned None / an object that
fails Pydantic validation. Each failure is recorded so the run notes stay honest.

Circuit breaker: a model that answers 404 (retired), 401/403 or "invalid API key" will not
recover by retrying, so it is disabled for the rest of the process and skipped immediately.

Rate limits: fail over immediately while another model is available; on the last model in the
chain, wait for the provider's "try again in Xs" hint (<= 60 s, max 3 waits).

LLM_MODE=heuristic skips the LLMs entirely (tests, offline demos).
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable, Sequence
from typing import Any, TypeVar

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.tools import BaseTool
from pydantic import BaseModel, ValidationError

from app.config import get_settings

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)
ATTEMPTS_PER_MODEL = 2
MAX_RATE_LIMIT_WAIT_S = 60  # longest provider-requested wait we honour (per-minute token limits)
MAX_RATE_LIMIT_WAITS = 3
_sleep = time.sleep  # tests replace this so they never actually wait

# Tests replace this with scripted fake models: list of (name, model).
_override_models: list[tuple[str, Any]] | None = None
_disabled: set[str] = set()  # models that failed fatally (404/401/403) in this process
_FATAL_RE = re.compile(r"\b(404|401|403)\b|NOT_FOUND|PERMISSION_DENIED|UNAUTHENTICATED|API_KEY_INVALID|API key not valid")
_TRANSIENT_RE = re.compile(r"\b(429|500|502|503|504)\b|RESOURCE_EXHAUSTED|UNAVAILABLE|RateLimit|Timeout", re.I)


def _is_fatal(exc: Exception) -> bool:
    """Retired model / bad key: retrying cannot help. Rate limits and 5xx are never fatal.
    Status codes are matched as whole tokens: a 429 message can contain e.g. 'retry in 40.4s'."""
    text = f"{type(exc).__name__} {exc}"
    if _TRANSIENT_RE.search(text):
        return False
    return "NotFound" in type(exc).__name__ or bool(_FATAL_RE.search(text))


def _salvage_json(exc: Exception) -> dict | None:
    """Some providers reject a reply that is valid JSON wrapped in prose/markdown (Groq:
    'tool_use_failed' with the text in `failed_generation`). Pull out the first JSON object
    so it can still be validated against the schema. Returns None if there is nothing usable."""
    body = getattr(exc, "body", None)
    text = ""
    if isinstance(body, dict):
        err = body.get("error", body)
        text = err.get("failed_generation") or "" if isinstance(err, dict) else ""
    if not text:
        m = re.search(r"'failed_generation': '(.*)'\}\}?\s*$", str(exc), re.S)
        text = m.group(1).encode().decode("unicode_escape", errors="ignore") if m else ""
    start = text.find("{")
    if start < 0:
        return None
    try:
        obj, _ = json.JSONDecoder().raw_decode(text[start:])
    except ValueError:
        return None
    if isinstance(obj, dict) and isinstance(obj.get("arguments"), dict):  # {"name": ..., "arguments": {...}}
        obj = obj["arguments"]
    return obj if isinstance(obj, dict) else None


def _short_error(exc: Exception) -> str:
    """One readable line: the provider's own message if present, else the first sentence."""
    msg = str(exc).replace("\n", " ")
    m = re.search(r"'message': '([^']{1,160})", msg)
    if m:
        code = re.search(r"\b(4\d\d|5\d\d)\b", msg)
        return f"{code.group(1) + ' ' if code else ''}{m.group(1)}"[:120]
    return re.split(r"\s\{|\. ", re.sub(r"^Error calling model '[^']+' ", "", msg), maxsplit=1)[0][:120]


def _record_failure(name: str, exc: Exception, task: str, attempt: int, notes: list[str]) -> bool:
    """Log a failure; returns True if the model is now disabled (stop retrying it)."""
    notes.append(f"{task}: {name} failed (attempt {attempt}): {_short_error(exc)}")
    log.debug("LLM %s failed: %s", name, str(exc)[:300])  # surfaced in run notes, keep the CLI clean
    if _is_fatal(exc):
        _disabled.add(name)
        notes.append(f"{task}: {name} disabled for this process (non-recoverable error)")
        return True
    return False


def set_models_for_testing(models: list[tuple[str, Any]] | None) -> None:
    """Inject fake chat models (or None to restore the real ones)."""
    global _override_models
    _override_models = models
    _disabled.clear()


def get_chat_models() -> list[tuple[str, BaseChatModel]]:
    """Configured models in fallback order. Empty list => heuristics only."""
    if _override_models is not None:
        return [(n, m) for n, m in _override_models if n not in _disabled]
    s = get_settings()
    if s.llm_mode == "heuristic":
        return []
    models: list[tuple[str, BaseChatModel]] = []
    if s.google_api_key:
        from langchain_google_genai import ChatGoogleGenerativeAI

        for model_name in dict.fromkeys(m for m in (s.gemini_model, s.gemini_fallback_model) if m):
            extra = {"temperature": 0} if model_name.startswith("gemini-2") else {}  # 3.x uses fixed sampling
            models.append(
                (
                    f"gemini:{model_name}",
                    ChatGoogleGenerativeAI(
                        model=model_name,
                        google_api_key=s.google_api_key,
                        timeout=s.llm_timeout_s,
                        max_retries=2,  # SDK-level retry for 429/5xx from Google
                        **extra,
                    ),
                )
            )
    if s.groq_api_key:
        from langchain_groq import ChatGroq

        # gpt-oss models are reasoning models: at the default effort the hidden reasoning used
        # up the output budget on 100-posting batches (truncated JSON -> HTTP 400). "low" fixes it.
        extra = {"reasoning_effort": "low"} if "gpt-oss" in s.groq_model else {}
        models.append(
            (
                f"groq:{s.groq_model}",
                ChatGroq(model=s.groq_model, api_key=s.groq_api_key, temperature=0, timeout=s.llm_timeout_s,
                         max_retries=2, max_tokens=8192, **extra),
            )
        )
    return [(n, m) for n, m in models if n not in _disabled]


def _retry_after_s(exc: Exception) -> float | None:
    """Seconds the provider asked us to wait on a rate limit ("try again in 34.8s"), if any."""
    text = str(exc)
    if not re.search(r"\b429\b|rate.?limit|RESOURCE_EXHAUSTED", text, re.I):
        return None
    m = re.search(r"(?:try again|retry) in (?:(\d+)m)?([\d.]+)s", text, re.I)
    if not m:
        return None
    return int(m.group(1) or 0) * 60 + float(m.group(2))


def _invoke_with_fallback(task: str, make_runnable: Callable[[Any], Any], check: Callable[[Any], Any],
                          messages: Sequence[BaseMessage], notes: list[str], salvage: bool = False) -> Any | None:
    """Shared retry/fallback loop for structured output and tool calls.

    - Each model gets ATTEMPTS_PER_MODEL attempts; malformed output counts as a failed attempt.
    - Fatal errors (retired model, bad key) disable the model and move on immediately.
    - Rate limits: if another model is still available we fail over at once (fastest);
      on the LAST model we wait for the provider's "try again in Xs" hint (<= 60 s, at most
      3 waits) instead of giving up. Waits do not consume attempts. This is what lets the
      Groq free tier (8k tokens/minute) process 3 parallel 100-posting batches.
    """
    models = get_chat_models()
    for idx, (name, model) in enumerate(models):
        is_last = idx == len(models) - 1
        runnable = make_runnable(model)
        attempt, waits = 1, 0
        while attempt <= ATTEMPTS_PER_MODEL:
            try:
                out = check(runnable.invoke(list(messages)))
                if notes:
                    notes.append(f"{task}: succeeded with {name} (attempt {attempt})")
                return out
            except (ValidationError, ValueError) as exc:
                notes.append(f"{task}: {name} malformed output (attempt {attempt}): {str(exc)[:120]}")
            except Exception as exc:  # network, quota, auth, provider-side parse errors
                recovered = _salvage_json(exc) if salvage else None
                if recovered is not None:
                    try:
                        out = check(recovered)
                        notes.append(f"{task}: {name} replied outside the schema; recovered and validated its JSON")
                        return out
                    except (ValidationError, ValueError):
                        pass  # not usable: treat as a normal failure below
                wait = _retry_after_s(exc)
                if is_last and wait is not None and wait <= MAX_RATE_LIMIT_WAIT_S and waits < MAX_RATE_LIMIT_WAITS:
                    waits += 1
                    notes.append(f"{task}: {name} rate-limited; waited {wait:.0f}s as instructed (wait {waits}/{MAX_RATE_LIMIT_WAITS})")
                    _sleep(wait + 1)
                    continue  # a wait is not a failed attempt
                if _record_failure(name, exc, task, attempt, notes):
                    break
            attempt += 1
    return None


def structured_call(schema: type[T], messages: Sequence[BaseMessage], *, task: str) -> tuple[T | None, list[str]]:
    """Return (validated schema instance or None, notes describing any failures)."""
    if not get_chat_models():
        return None, [f"{task}: no LLM configured, used deterministic fallback"]

    def check(out: Any) -> T:
        if out is None:
            raise ValueError("empty structured output")
        if isinstance(out, dict):
            out = schema.model_validate(out)
        if not isinstance(out, schema):
            raise ValueError(f"unexpected output type {type(out).__name__}")
        return out

    notes: list[str] = []
    out = _invoke_with_fallback(task, lambda m: m.with_structured_output(schema), check, messages, notes, salvage=True)
    if out is None:
        notes.append(f"{task}: all LLMs failed, used deterministic fallback")
    return out, notes


def tool_call_round(
    tools: list[BaseTool], messages: Sequence[BaseMessage], *, task: str
) -> tuple[AIMessage | None, list[str]]:
    """Ask a tool-bound model for its next message (which should contain tool_calls)."""
    if not get_chat_models():
        return None, [f"{task}: no LLM configured, used deterministic tool calls"]

    def check(msg: Any) -> AIMessage:
        if not isinstance(msg, AIMessage):
            raise ValueError("not an AIMessage")
        return msg

    notes: list[str] = []
    out = _invoke_with_fallback(task, lambda m: m.bind_tools(tools), check, messages, notes)
    if out is None:
        notes.append(f"{task}: all LLMs failed, used deterministic tool calls")
    return out, notes
