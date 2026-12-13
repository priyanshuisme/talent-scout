"""Skill canonicalisation and counting (pure Python).

The LLM extracts skills per posting and is asked to merge variants, but we never rely on
that alone: every skill name passes through `canonical_skill`, which merges known variants
("Postgres" = "PostgreSQL", "MS Excel" = "Excel", "PowerBI" = "Power BI"), and counting is
done here, once per posting (a posting that says "SQL" three times counts once).

`keyword_skills` finds exact mentions of known skills. It is the offline fallback when no
LLM is available, and it is also UNIONED with the LLM's output per posting: on real Jooble
snippets the LLM alone missed many explicit mentions (e.g. Java), while exact matches are
high-precision. Both sources still count once per posting.

Over-claiming guards (snippets are short, so every false positive matters):
- `skill_in_text`: an LLM skill is kept only if it (or a known spelling) appears in the posting.
- Ambiguous words (Go, Excel, R, PLC) count only in a list of skills or when the LLM agrees.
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

# Surface forms that are ALSO common words or company suffixes, so even a correctly-cased match is
# weak evidence: "Go above and beyond", "Go-to-market", "Excel in a fast-paced team", "Grade R",
# "Barclays PLC". They count only (a) in a list context ("SQL, Excel, Power BI", "Python/R",
# "SQL, Python and R"), or (b) when the LLM also extracted that skill from the same posting.
# Unambiguous spellings ("golang", "MS Excel", "advanced excel") always count.
AMBIGUOUS_FORMS = {"go", "excel", "r", "plc"}

# Longest variants first so "advanced excel" wins over "excel", "power bi" over "r".
_VOCAB = sorted((v for v in SKILL_ALIASES if v not in CASE_SENSITIVE and len(v) > 1), key=len, reverse=True)
_VOCAB_RE = re.compile(
    r"(?<![a-z0-9+#/])(" + "|".join(re.escape(v) for v in _VOCAB) + r")(?![a-z0-9+#])",
    re.IGNORECASE,
)
_CASED_RE = re.compile(r"(?<![A-Za-z0-9+#/])(" + "|".join(re.escape(v) for v in CASE_SENSITIVE.values()) + r")(?![A-Za-z0-9+#])")
# Single-letter languages ("R", "C") only count when written as a standalone capital letter.
_SINGLE_R = re.compile(r"(?<![A-Za-z0-9])R(?![A-Za-z0-9&])")
_LIST_PUNCT = set(",/|;&()")
_LIST_CONNECTOR_LEFT = re.compile(r",[^,.;:]{1,40}\b(?:and|or)\s+$", re.IGNORECASE)  # "SQL, Python and |R"
_CAPITALISED_WORD_LEFT = re.compile(r"\b[A-Z][A-Za-z&.'-]+\s+$")  # "Barclays |PLC"


def _in_list_context(text: str, start: int, end: int, form: str) -> bool:
    """True when an ambiguous token sits in a list of skills rather than in prose."""
    left, right = text[:start].rstrip(), text[end:].lstrip()
    if form == "plc" and _CAPITALISED_WORD_LEFT.search(text[max(0, start - 40):start]):
        return False  # "Barclays PLC": a company suffix, not a programmable logic controller
    if (left and left[-1] in _LIST_PUNCT) or (right and right[0] in _LIST_PUNCT):
        return True
    return bool(_LIST_CONNECTOR_LEFT.search(text[max(0, start - 60):start]))


def keyword_skills(text: str, confirmed: set[str] | frozenset[str] = frozenset()) -> list[str]:
    """Exact mentions of known skills, canonicalised and unique (high precision).

    `confirmed` = skills the LLM extracted (and that passed `skill_in_text`) for the same posting;
    they let an ambiguous token count outside a list context."""
    text = text or ""
    hits: list[tuple[re.Match[str], str]] = [(m, SKILL_ALIASES[m.group(1).lower()]) for m in _VOCAB_RE.finditer(text)]
    hits += [(m, SKILL_ALIASES[m.group(1).lower()]) for m in _CASED_RE.finditer(text)]
    hits += [(m, "R") for m in _SINGLE_R.finditer(text)]
    found: set[str] = set()
    for m, canon in hits:
        form = m.group(0).lower()
        if form in AMBIGUOUS_FORMS and canon not in confirmed and not _in_list_context(text, m.start(), m.end(), form):
            continue
        found.add(canon)
    return sorted(found)


def skill_in_text(skill: str, text: str) -> bool:
    """Grounding check for an LLM-extracted skill: does the skill, or a known spelling of it,
    actually appear in this posting's text? Skills the model inferred from the job title's
    "usual" requirements, or that an instruction hidden in a snippet asked for, are dropped.
    Ambiguous short forms ("Go", "R", "Excel", "PLC") must appear exactly as written, as a word."""
    canon = canonical_skill(skill)
    if not canon or not text:
        return False
    forms = {_norm(skill), canon.lower()} | {alias for alias, c in SKILL_ALIASES.items() if c == canon}
    for form in filter(None, forms):
        if form in AMBIGUOUS_FORMS or len(form) <= 2:
            cased = CASE_SENSITIVE.get(form, canon if form == canon.lower() else form.upper())
            if re.search(rf"(?<![A-Za-z0-9+#]){re.escape(cased)}(?![A-Za-z0-9+#-])", text):
                return True
        elif re.search(rf"(?<![a-z0-9+#]){re.escape(form)}(?![a-z0-9+#])", text, re.IGNORECASE):
            return True
    return False
