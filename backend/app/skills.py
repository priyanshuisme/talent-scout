"""Skill canonicalisation and counting (pure Python).

The LLM extracts skills per posting and is asked to merge variants, but we never rely on
that alone: every skill name passes through `canonical_skill`, which merges known variants
("Postgres" = "PostgreSQL", "MS Excel" = "Excel", "PowerBI" = "Power BI"), and counting is
done here, once per posting (a posting that says "SQL" three times counts once).

`keyword_skills` finds exact mentions of known skills. It is the offline fallback when no
LLM is available, and it is also UNIONED with the LLM's output per posting: on real Jooble
snippets the LLM alone missed many explicit mentions (e.g. Java), while exact matches are
high-precision. Both sources still count once per posting.
"""

from __future__ import annotations

import re
from collections import Counter

# variant (lower-case) -> canonical display name
SKILL_ALIASES: dict[str, str] = {
    "postgres": "PostgreSQL", "postgresql": "PostgreSQL", "psql": "PostgreSQL",
    "mysql": "MySQL", "sql": "SQL", "t-sql": "SQL", "tsql": "SQL", "ms sql": "SQL Server", "sql server": "SQL Server",
    "excel": "Excel", "ms excel": "Excel", "microsoft excel": "Excel", "advanced excel": "Excel",
    "power bi": "Power BI", "powerbi": "Power BI", "power-bi": "Power BI", "microsoft power bi": "Power BI",
    "tableau": "Tableau", "looker": "Looker", "qlik": "Qlik",
    "python": "Python", "pandas": "pandas", "numpy": "NumPy", "r": "R",
    "js": "JavaScript", "javascript": "JavaScript", "typescript": "TypeScript", "ts": "TypeScript",
    "react": "React", "react.js": "React", "reactjs": "React", "node": "Node.js", "node.js": "Node.js", "nodejs": "Node.js",
    "java": "Java", "go": "Go", "golang": "Go", "c++": "C++", "cpp": "C++",
    "aws": "AWS", "amazon web services": "AWS", "gcp": "GCP", "google cloud": "GCP", "azure": "Azure",
    "k8s": "Kubernetes", "kubernetes": "Kubernetes", "docker": "Docker",
    "ci/cd": "CI/CD", "cicd": "CI/CD", "microservices": "Microservices",
    "snowflake": "Snowflake", "bigquery": "BigQuery", "big query": "BigQuery", "etl": "ETL",
    "statistics": "Statistics", "stats": "Statistics", "a/b testing": "A/B testing", "ab testing": "A/B testing",
    "experimentation": "A/B testing",
    "data visualization": "Data visualisation", "data visualisation": "Data visualisation",
    "dashboarding": "Dashboards", "dashboards": "Dashboards",
    "google analytics": "Google Analytics", "ga4": "Google Analytics",
    "jira": "Jira", "agile": "Agile", "scrum": "Scrum",
    "seo": "SEO", "sem": "SEM", "google ads": "Google Ads", "meta ads": "Meta Ads", "facebook ads": "Meta Ads",
    "hubspot": "HubSpot", "crm": "CRM", "email marketing": "Email marketing", "content strategy": "Content strategy",
    "brand strategy": "Brand strategy", "campaign management": "Campaign management",
    "autocad": "AutoCAD", "civil 3d": "Civil 3D", "solidworks": "SolidWorks", "microstation": "MicroStation",
    "pe license": "PE license", "professional engineer": "PE license", "eit": "EIT", "gd&t": "GD&T",
    "hvac": "HVAC", "fea": "FEA", "ansys": "ANSYS", "matlab": "MATLAB", "plc": "PLC", "scada": "SCADA",
    "six sigma": "Six Sigma", "forklift": "Forklift", "forklift certification": "Forklift",
    "rf scanner": "RF scanner", "pallet jack": "Pallet jack", "osha": "OSHA", "inventory": "Inventory management",
    "inventory management": "Inventory management",
    "qiskit": "Qiskit", "cirq": "Cirq", "linear algebra": "Linear algebra",
    "roadmapping": "Roadmapping", "prds": "PRDs", "user research": "User research",
    "stakeholder management": "Stakeholder management",
}


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip().lower().strip(".,;:()"))


def canonical_skill(name: str) -> str | None:
    """Canonical display name for a skill, or None for empty/garbage input."""
    key = _norm(name)
    if not key or len(key) > 40:
        return None
    if key in SKILL_ALIASES:
        return SKILL_ALIASES[key]
    # "Postgres DB" / "AWS cloud": try the first word / without a trailing generic word
    for suffix in (" db", " database", " cloud", " skills", " programming", " language"):
        if key.endswith(suffix) and key.removesuffix(suffix) in SKILL_ALIASES:
            return SKILL_ALIASES[key.removesuffix(suffix)]
    return name.strip()[:1].upper() + name.strip()[1:] if name.strip() else None


def count_skills(per_posting: dict[str, list[str]]) -> list[tuple[str, int]]:
    """Count each canonical skill at most ONCE per posting; most frequent first."""
    counter: Counter[str] = Counter()
    for skills in per_posting.values():
        canon = {c for s in skills if (c := canonical_skill(s))}
        counter.update(canon)
    return sorted(counter.items(), key=lambda kv: (-kv[1], kv[0].lower()))


# Variants that are also ordinary words ("go to market", "excel at", "ts") only count when
# written exactly like the tool name.
CASE_SENSITIVE = {"go": "Go", "excel": "Excel", "ts": "TS", "js": "JS", "sem": "SEM", "stats": "Stats", "node": "Node"}

# Longest variants first so "advanced excel" wins over "excel", "power bi" over "r".
_VOCAB = sorted((v for v in SKILL_ALIASES if v not in CASE_SENSITIVE and len(v) > 1), key=len, reverse=True)
_VOCAB_RE = re.compile(
    r"(?<![a-z0-9+#/])(" + "|".join(re.escape(v) for v in _VOCAB) + r")(?![a-z0-9+#])",
    re.IGNORECASE,
)
_CASED_RE = re.compile(r"(?<![A-Za-z0-9+#/])(" + "|".join(re.escape(v) for v in CASE_SENSITIVE.values()) + r")(?![A-Za-z0-9+#])")
# Single-letter languages ("R", "C") only count when written as a standalone capital letter.
_SINGLE_R = re.compile(r"(?<![A-Za-z0-9])R(?![A-Za-z0-9&])")


def keyword_skills(text: str) -> list[str]:
    """Offline extractor: known skill variants found in the text, canonicalised and unique."""
    found = {SKILL_ALIASES[m.group(1).lower()] for m in _VOCAB_RE.finditer(text or "")}
    found |= {SKILL_ALIASES[m.group(1).lower()] for m in _CASED_RE.finditer(text or "")}
    if _SINGLE_R.search(text or ""):
        found.add("R")
    return sorted(found)
