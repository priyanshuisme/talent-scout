"""Tiny, dependency-free location helper.

Used for three things:
1. Choosing the Jooble country host/key (each country needs its own key).
2. Picking a default currency for salary strings without a currency marker.
3. Telling the clarity check whether a location is a whole state/country (broad) or a city.

It only knows the places we need; unknown locations return None and the caller degrades
gracefully (the user's stored preferred country is used instead, then "US").
"""

from __future__ import annotations

COUNTRY_CURRENCY: dict[str, str] = {
    "US": "USD",
    "IN": "INR",
    "UK": "GBP",
    "DE": "EUR",
    "FR": "EUR",
    "NL": "EUR",
    "CA": "CAD",
    "AU": "AUD",
    "SG": "SGD",
    "AE": "AED",
    "UA": "UAH",
    "PL": "PLN",
}

COUNTRY_NAMES: dict[str, str] = {
    "usa": "US", "us": "US", "united states": "US", "america": "US",
    "india": "IN", "in": "IN",
    "uk": "UK", "united kingdom": "UK", "england": "UK", "britain": "UK",
    "germany": "DE", "france": "FR", "netherlands": "NL", "canada": "CA",
    "australia": "AU", "singapore": "SG", "uae": "AE", "dubai": "AE",
    "ukraine": "UA", "poland": "PL",
}

US_STATES: dict[str, str] = {
    "al": "Alabama", "ak": "Alaska", "az": "Arizona", "ar": "Arkansas", "ca": "California",
    "co": "Colorado", "ct": "Connecticut", "de": "Delaware", "fl": "Florida", "ga": "Georgia",
    "hi": "Hawaii", "id": "Idaho", "il": "Illinois", "in": "Indiana", "ia": "Iowa",
    "ks": "Kansas", "ky": "Kentucky", "la": "Louisiana", "me": "Maine", "md": "Maryland",
    "ma": "Massachusetts", "mi": "Michigan", "mn": "Minnesota", "ms": "Mississippi",
    "mo": "Missouri", "mt": "Montana", "ne": "Nebraska", "nv": "Nevada", "nh": "New Hampshire",
    "nj": "New Jersey", "nm": "New Mexico", "ny": "New York", "nc": "North Carolina",
    "nd": "North Dakota", "oh": "Ohio", "ok": "Oklahoma", "or": "Oregon", "pa": "Pennsylvania",
    "ri": "Rhode Island", "sc": "South Carolina", "sd": "South Dakota", "tn": "Tennessee",
    "tx": "Texas", "ut": "Utah", "vt": "Vermont", "va": "Virginia", "wa": "Washington",
    "wv": "West Virginia", "wi": "Wisconsin", "wy": "Wyoming",
}
_US_STATE_NAMES = {v.lower() for v in US_STATES.values()}

# City -> state, used to widen a city search to its state before the whole country.
US_CITY_STATE: dict[str, str] = {
    "new york": "New York", "nyc": "New York", "los angeles": "California", "chicago": "Illinois",
    "houston": "Texas", "dallas": "Texas", "austin": "Texas", "san antonio": "Texas", "fort worth": "Texas",
    "el paso": "Texas", "plano": "Texas", "irving": "Texas", "san francisco": "California",
    "san diego": "California", "san jose": "California", "seattle": "Washington", "boston": "Massachusetts",
    "atlanta": "Georgia", "denver": "Colorado", "miami": "Florida", "phoenix": "Arizona",
    "washington dc": "District of Columbia",
}
US_CITIES = set(US_CITY_STATE)
INDIA_CITY_STATE: dict[str, str] = {
    "bangalore": "Karnataka", "bengaluru": "Karnataka", "mysore": "Karnataka", "mumbai": "Maharashtra",
    "pune": "Maharashtra", "hyderabad": "Telangana", "chennai": "Tamil Nadu", "kolkata": "West Bengal",
    "ahmedabad": "Gujarat", "jaipur": "Rajasthan", "kochi": "Kerala", "gurgaon": "Haryana", "gurugram": "Haryana",
}


def state_for_city(location: str | None) -> str | None:
    """'Austin' / 'Austin, TX' -> 'Texas'; 'Pune' -> 'Maharashtra'; None if unknown."""
    if not location:
        return None
    first = location.split(",")[0].strip().lower()
    second = location.split(",")[1].strip().lower() if "," in location else ""
    if second in US_STATES:  # "Austin, TX"
        return US_STATES[second]
    if second and (second in _US_STATE_NAMES or second in INDIA_STATES):
        return location.split(",")[1].strip()
    return US_CITY_STATE.get(first) or INDIA_CITY_STATE.get(first)

INDIA_CITIES = {
    "bangalore", "bengaluru", "mumbai", "bombay", "delhi", "new delhi", "gurgaon", "gurugram",
    "noida", "hyderabad", "chennai", "pune", "kolkata", "ahmedabad", "jaipur", "kochi",
    "coimbatore", "indore", "chandigarh", "trivandrum", "thiruvananthapuram", "mysore",
}
INDIA_STATES = {
    "karnataka", "maharashtra", "tamil nadu", "telangana", "kerala", "gujarat", "rajasthan",
    "uttar pradesh", "west bengal", "haryana", "punjab",
}

UK_CITIES = {"london", "manchester", "birmingham", "edinburgh", "glasgow", "leeds", "bristol"}


def _parts(location: str) -> list[str]:
    return [p.strip().lower() for p in location.replace(";", ",").split(",") if p.strip()]


def country_for_location(location: str | None) -> str | None:
    """Best-effort ISO-2 country code for a free-text location, or None if unknown."""
    if not location:
        return None
    parts = _parts(location)
    # "Indianapolis, IN" / "Portland, OR": a trailing 2-letter US state code after a place name means
    # the US, even when the code is also a country code (IN = India). An Indian city before it
    # ("Bangalore, IN") still means India.
    if len(parts) >= 2 and len(parts[-1]) == 2 and parts[-1] in US_STATES and not (
        parts[-2] in INDIA_CITIES or parts[-2] in INDIA_STATES or parts[-2] in UK_CITIES
    ):
        return "US"
    for part in reversed(parts):
        if part in COUNTRY_NAMES:
            return COUNTRY_NAMES[part]
        if part in INDIA_CITIES or part in INDIA_STATES:
            return "IN"
        if part in US_CITIES or part in _US_STATE_NAMES or (len(part) == 2 and part in US_STATES):
            return "US"
        if part in UK_CITIES:
            return "UK"
    return None


def currency_for_country(country: str | None) -> str | None:
    """Default currency for a country code."""
    return COUNTRY_CURRENCY.get((country or "").upper())


def is_broad_location(location: str | None) -> bool:
    """True when the location is a whole state or country rather than a city/metro.

    "Texas" spans several distinct job markets (Houston, Dallas, Austin...), which is why
    the clarity check asks whether the user means the whole state or one city.
    """
    if not location:
        return True
    parts = _parts(location)
    if not parts:
        return True
    first = parts[0]
    return (
        first in _US_STATE_NAMES
        or first in INDIA_STATES
        or first in COUNTRY_NAMES
        or (len(parts) == 1 and len(first) == 2 and first in US_STATES)
    )
