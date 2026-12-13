"""Node: intake (Step 1)."""

from __future__ import annotations

import re
from typing import Any

from langgraph.config import get_store

from app.config import get_settings
from app.geo import country_for_location, currency_for_country
from app.memory import load_preferences, save_preferences
from app.models import HiringRequest
from app.salary import USD_RATES
from app.state import ScoutState


def parse_raw_request(text: str) -> dict[str, Any]:
    """'Data Analyst, Bangalore' / 'Software Engineer in Austin, TX' -> {role, location}."""
    text = " ".join((text or "").split())
    m = re.match(r"^(?P<role>.+?)\s+(?:in|at|near|based in)\s+(?P<loc>.+)$", text, re.I)
    if m:
        return {"role": m["role"].strip(" ,"), "location": m["loc"].strip(" ,")}
    role, _, loc = text.partition(",")
    return {"role": role.strip(), "location": loc.strip()}


CURRENCY_ALIASES = {
    "RS": "INR", "RS.": "INR", "RUPEE": "INR", "RUPEES": "INR", "₹": "INR",
    "$": "USD", "US$": "USD", "DOLLAR": "USD", "DOLLARS": "USD",
    "€": "EUR", "EURO": "EUR", "EUROS": "EUR", "£": "GBP", "POUND": "GBP", "POUNDS": "GBP",
}


def normalise_currency(value: str | None) -> str | None:
    """ISO code we can convert to (static FX table), or None. 'rupees' -> 'INR', 'XYZ' -> None.
    An unknown code must not be used: every salary would fail conversion and look 'undisclosed'."""
    if not value:
        return None
    code = CURRENCY_ALIASES.get(value.strip().upper(), value.strip().upper())
    return code if code in USD_RATES else None


def _store_or_none():
    try:
        return get_store()
    except Exception:  # graph compiled without a store (e.g. some tests)
        return None


def intake(state: ScoutState) -> dict[str, Any]:
    """Validate the hiring request and apply remembered user preferences.

    - Accepts a structured `request` dict or a free-text `raw_request` ("Engineer, Texas").
    - Loads the user's preferences from the long-term Store and fills what the request
      leaves out: reporting currency (explicit > remembered > location default) and country.
    - Saves explicitly stated preferences back to the Store for future runs.
    Every preference applied is recorded as an assumption so the brief is transparent.
    """
    raw = state.get("request") or parse_raw_request(state.get("raw_request", ""))
    req = HiringRequest.model_validate(raw)
    user_id = state.get("user_id") or get_settings().user_id
    store = _store_or_none()
    prefs = load_preferences(store, user_id)
    assumptions: list[str] = []

    country = req.country or country_for_location(req.location)
    if not country and prefs.get("country"):
        country = prefs["country"]
        assumptions.append(f"Location '{req.location or 'not given'}' has no known country; used your remembered country {country}.")

    requested = normalise_currency(req.currency)
    if req.currency and requested is None:
        assumptions.append(f"Currency '{req.currency}' is not supported (known: {', '.join(USD_RATES)}); ignored it.")
    if requested:
        currency, source = requested, "explicit"
    elif prefs.get("currency"):
        currency, source = prefs["currency"], "remembered"
        assumptions.append(f"Reporting pay in {currency} (your remembered preference).")
    else:
        currency, source = currency_for_country(country), "location"

    # Remember what the user told us (explicit currency, and the country they searched).
    save_preferences(store, user_id, {"currency": requested, "country": country})

    req = req.model_copy(update={"country": country, "currency": currency, "currency_source": source})
    return {
        "request": req.model_dump(),
        "user_id": user_id,
        "preferences": prefs,
        "clarification_round": state.get("clarification_round", 0),
        "broaden_retries": 0,
        "live_calls_used": 0,
        "assumptions": assumptions,
    }
