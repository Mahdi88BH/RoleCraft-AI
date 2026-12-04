"""Deterministic keyword gap analysis.

The LLM analyses the job description.  This module decides which keywords are
actually supported by the candidate's CV, using explicit aliases and evidence
snippets so the rewriter cannot invent missing experience.
"""

from __future__ import annotations

import re

from renderer import render_ats_text
from state import CVData, JobAnalysis, MatchPlan

ALIASES: dict[str, tuple[str, ...]] = {
    "JavaScript": ("javascript", "js", "ecmascript"),
    "TypeScript": ("typescript", "ts"),
    "PostgreSQL": ("postgresql", "postgres", "psql"),
    "MySQL": ("mysql",),
    "SQL": ("sql", "structured query language"),
    "NoSQL": ("nosql", "mongodb", "mongo", "redis", "cassandra", "dynamodb"),
    "Python": ("python", "python3"),
    "Java": ("java",),
    "C#": ("c#", "c sharp", "csharp"),
    "C++": ("c++", "cpp"),
    "Go": ("golang", "go lang"),
    "Rust": ("rust",),
    "React": ("react", "react.js", "reactjs"),
    "Angular": ("angular", "angularjs"),
    "Vue": ("vue", "vue.js", "vuejs"),
    "Node.js": ("node.js", "nodejs", "node"),
    "Django": ("django",),
    "Flask": ("flask",),
    "FastAPI": ("fastapi", "fast api"),
    "Spring": ("spring", "spring boot"),
    ".NET": (".net", "dotnet", "asp.net"),
    "REST": ("rest", "restful", "rest api", "rest apis"),
    "GraphQL": ("graphql",),
    "gRPC": ("grpc",),
    "AWS": ("aws", "amazon web services"),
    "Azure": ("azure", "microsoft azure"),
    "GCP": ("gcp", "google cloud", "google cloud platform"),
    "Docker": ("docker", "containers"),
    "Kubernetes": ("kubernetes", "k8s"),
    "Terraform": ("terraform", "iac"),
    "CI/CD": ("ci/cd", "cicd", "continuous integration", "continuous delivery"),
    "Git": ("git", "github", "gitlab"),
    "Linux": ("linux", "unix"),
    "Bash": ("bash", "shell scripting"),
    "Machine Learning": ("machine learning", "ml"),
    "Deep Learning": ("deep learning", "neural networks"),
    "NLP": ("nlp", "natural language processing"),
    "Data Analysis": ("data analysis", "data analytics"),
    "Pandas": ("pandas",),
    "NumPy": ("numpy",),
    "TensorFlow": ("tensorflow",),
    "PyTorch": ("pytorch",),
    "Spark": ("spark", "apache spark"),
    "Kafka": ("kafka", "apache kafka"),
    "Airflow": ("airflow", "apache airflow"),
    "ETL": ("etl", "extract transform load"),
    "Tableau": ("tableau",),
    "Power BI": ("power bi", "powerbi"),
    "Agile": ("agile", "scrum", "kanban"),
    "Project Management": ("project management", "program management"),
    "Leadership": ("leadership", "led", "leading", "managed", "manager"),
    "Communication": ("communication", "communicated", "stakeholder"),
    "Problem Solving": ("problem solving", "problem-solving", "troubleshooting"),
    "Customer Service": ("customer service", "customer support"),
    "Sales": ("sales", "business development"),
    "Marketing": ("marketing", "seo", "sem"),
    "Accounting": ("accounting", "bookkeeping", "reconciliation"),
    "Excel": ("excel", "spreadsheets", "vlookup", "pivot tables"),
    "Figma": ("figma",),
    "Photoshop": ("photoshop",),
    "Arabic": ("arabic", "العربية"),
    "English": ("english",),
    "French": ("french", "français", "francais"),
    "Spanish": ("spanish", "español", "espanol"),
}

_ALIAS_TO_CANONICAL: dict[str, str] = {}
for canonical, aliases in ALIASES.items():
    for alias in (canonical, *aliases):
        _ALIAS_TO_CANONICAL[alias.casefold()] = canonical

_STOP_TERMS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "the",
    "to",
    "with",
}


def _normalize_term(value: str) -> str:
    return re.sub(r"\s+", " ", value.casefold().replace("_", " ")).strip()


def canonical_keyword(raw: str) -> str:
    """Map aliases to a stable display keyword, preserving unknown terms."""
    cleaned = re.sub(r"\s+", " ", str(raw or "").strip().lstrip("-*•").strip())
    if not cleaned:
        return ""
    canonical = _ALIAS_TO_CANONICAL.get(cleaned.casefold())
    if canonical:
        return canonical
    # Strip trailing punctuation/seniority qualifiers before a second lookup.
    without_punct = re.sub(r"[\s,.;:()]+$", "", cleaned)
    canonical = _ALIAS_TO_CANONICAL.get(without_punct.casefold())
    return canonical or without_punct


def dedupe_terms(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        canonical = canonical_keyword(value)
        key = _normalize_term(canonical)
        if canonical and key not in seen:
            seen.add(key)
            result.append(canonical)
    return result


def _requirement_terms(job: JobAnalysis) -> list[tuple[str, int]]:
    """Return (keyword, weight); must-have skills weigh more."""
    weighted: list[tuple[str, int]] = []
    for value in job.must_have_skills:
        weighted.append((value, 3))
    for value in job.key_requirements:
        if len(value.split()) <= 6:
            weighted.append((value, 2))
        else:
            for part in re.split(r"[,;/]", value):
                if 1 <= len(part.split()) <= 5:
                    weighted.append((part, 2))
    for value in job.keywords:
        weighted.append((value, 2))
    for value in job.nice_to_have:
        weighted.append((value, 1))

    seen: set[str] = set()
    unique: list[tuple[str, int]] = []
    for raw, weight in weighted:
        canonical = canonical_keyword(raw)
        key = _normalize_term(canonical)
        if not canonical or key in seen:
            continue
        if key in _STOP_TERMS:
            continue
        seen.add(key)
        unique.append((canonical, weight))
    return unique


def _term_aliases(canonical: str) -> tuple[str, ...]:
    aliases = ALIASES.get(canonical, ())
    return tuple(dict.fromkeys((canonical, *aliases)))


def _contains_alias(text: str, alias: str) -> bool:
    pattern = rf"(?<!\w){re.escape(alias)}(?!\w)"
    return bool(re.search(pattern, text, flags=re.IGNORECASE))


def _evidence_for(cv: CVData, canonical: str) -> str:
    lines = [line.strip() for line in render_ats_text(cv).splitlines()]
    aliases = _term_aliases(canonical)
    for line in lines:
        if any(_contains_alias(line, alias) for alias in aliases):
            return line[:180]
    return ""


def build_match_plan(cv: CVData, job: JobAnalysis) -> MatchPlan:
    """Compute supported, missing and emphasised keywords plus a match score."""
    cv_text = render_ats_text(cv)
    terms = _requirement_terms(job)

    supported: list[str] = []
    unsupported: list[str] = []
    evidence: dict[str, str] = {}
    earned = 0
    total = 0

    for canonical, weight in terms:
        total += weight
        if any(_contains_alias(cv_text, alias) for alias in _term_aliases(canonical)):
            supported.append(canonical)
            earned += weight
            snippet = _evidence_for(cv, canonical)
            if snippet:
                evidence[canonical] = snippet
        else:
            unsupported.append(canonical)

    score = round((earned / total) * 100) if total else 0
    return MatchPlan(
        keywords_to_emphasise=supported,
        supported_keywords=supported,
        unsupported_keywords=unsupported,
        evidence_map=evidence,
        present_keywords=supported,
        match_score_before=score,
    )


def compute_match_score(cv: CVData, job: JobAnalysis) -> int:
    """Recompute the same deterministic score after rendering/rewriting."""
    return build_match_plan(cv, job).match_score_before
