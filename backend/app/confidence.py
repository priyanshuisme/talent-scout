"""Confidence tags for insights: High / Medium / Low, decided in code (never by the LLM).

Thresholds and why:

- HIGH_MIN_N = 30. Below ~30 observations a sample median and especially the quartiles
  (the IQR we report) move a lot when one or two postings are added or removed; 30 is the
  usual rule of thumb for a sample to be "large enough" for stable summary statistics.
- MEDIUM_MIN_N = 10. With 10-29 postings the direction of a finding is usually right but the
  exact number is not; we share it with a caveat. Under 10, a single unusual posting can flip
  the conclusion, so it is "directional only" (Low).
- Consistency check: even with n >= 30, evidence is downgraded to Medium if it is MIXED,
  e.g. a salary IQR wider than 60% of the median (pay depends heavily on seniority/company),
  or more than 25% of the salaries needed their pay period guessed.
- Skills come only from short Jooble snippets (not full job descriptions), so skill insights
  are capped at Medium regardless of n: absence of a skill in a snippet is not evidence.
"""

from __future__ import annotations

from typing import Literal

Confidence = Literal["High", "Medium", "Low"]

HIGH_MIN_N = 30
MEDIUM_MIN_N = 10
MAX_RELATIVE_IQR_FOR_HIGH = 0.60  # (p75 - p25) / median
MAX_INFERRED_PERIOD_SHARE_FOR_HIGH = 0.25


def confidence_for(n: int, *, consistent: bool = True, cap: Confidence | None = None) -> Confidence:
    """Map sample size (+ a consistency flag, + an optional ceiling) to a confidence tag."""
    if n >= HIGH_MIN_N and consistent:
        level: Confidence = "High"
    elif n >= MEDIUM_MIN_N:
        level = "Medium"
    else:
        level = "Low"
    order = ["Low", "Medium", "High"]
    if cap is not None and order.index(level) > order.index(cap):
        level = cap
    return level


def salary_is_consistent(median: float | None, p25: float | None, p75: float | None, inferred_share: float) -> bool:
    """True when the salary evidence is tight enough to be called High confidence."""
    if not median or p25 is None or p75 is None:
        return False
    return (p75 - p25) / median <= MAX_RELATIVE_IQR_FOR_HIGH and inferred_share <= MAX_INFERRED_PERIOD_SHARE_FOR_HIGH
