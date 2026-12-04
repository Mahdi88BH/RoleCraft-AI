"""Truthfulness, change, coverage and completeness checks for rewrites."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from gap_analysis import (
    ALIASES,
    build_match_plan,
    canonical_keyword,
    compute_match_score,
)
from renderer import normalize_text, render_ats_text
from state import CVData, JobAnalysis

NUMBER_RE = re.compile(
    r"(?<!\w)\$?\d[\d,.]*(?:\s?%|\s?(?:k|m|bn|x|percent)\b)?",
    flags=re.IGNORECASE,
)


@dataclass
class VerificationResult:
    issues: list[str] = field(default_factory=list)
    score_after: int = 0
    change_fraction: float = 0.0
    summary_changed: bool = False
    truthfulness_ok: bool = True
    coverage_ok: bool = True
    change_ok: bool = True
    completeness_ok: bool = True

    @property
    def ok(self) -> bool:
        return not self.issues


def _norm(value: str) -> str:
    return normalize_text(value or "")


def _numbers(text: str) -> set[str]:
    values: set[str] = set()
    for match in NUMBER_RE.finditer(text or ""):
        value = match.group(0).replace(" ", "").replace(",", "").casefold()
        value = value.rstrip(".")
        if value:
            values.add(value)
    return values


def _skill_aliases(skill: str) -> tuple[str, ...]:
    canonical = canonical_keyword(skill)
    aliases = ALIASES.get(canonical, ())
    return tuple(dict.fromkeys((skill, canonical, *aliases)))


def _contains_alias(text: str, alias: str) -> bool:
    if not alias:
        return False
    pattern = rf"(?<!\w){re.escape(alias)}(?!\w)"
    return bool(re.search(pattern, text, flags=re.IGNORECASE))


def _set_mismatches(
    label: str,
    original_values: list[str],
    rebuilt_values: list[str],
    issues: list[str],
) -> None:
    original = {_norm(value) for value in original_values if value.strip()}
    rebuilt = {_norm(value) for value in rebuilt_values if value.strip()}
    if original == rebuilt:
        return
    missing = sorted(original - rebuilt)
    invented = sorted(rebuilt - original)
    if missing:
        issues.append(f"Truthfulness: {label} changed or removed: {', '.join(missing)}")
    if invented:
        issues.append(f"Truthfulness: new {label} invented: {', '.join(invented)}")


def _bullet_similarity(left: str, right: str) -> float:
    return SequenceMatcher(None, _norm(left), _norm(right)).ratio()


def compute_change_fraction(original: CVData, rebuilt: CVData) -> float:
    """Fraction of original bullets that were materially rewritten."""
    original_bullets = [
        bullet
        for job in original.work_experience
        for bullet in job.bullet_points
        if bullet.strip()
    ]
    if not original_bullets:
        return 0.0

    rebuilt_bullets = [
        bullet
        for job in rebuilt.work_experience
        for bullet in job.bullet_points
        if bullet.strip()
    ]
    if not rebuilt_bullets:
        return 0.0

    changed = 0
    for bullet in original_bullets:
        best = max(_bullet_similarity(bullet, candidate) for candidate in rebuilt_bullets)
        if best < 0.80:
            changed += 1
    return changed / len(original_bullets)


def truthfulness_issues(
    original: CVData,
    rebuilt: CVData,
    original_raw_text: str = "",
) -> list[str]:
    issues: list[str] = []
    original_text = f"{original_raw_text}\n{render_ats_text(original)}"

    _set_mismatches(
        "companies",
        [job.company for job in original.work_experience],
        [job.company for job in rebuilt.work_experience],
        issues,
    )
    _set_mismatches(
        "job titles",
        [job.title for job in original.work_experience],
        [job.title for job in rebuilt.work_experience],
        issues,
    )
    _set_mismatches(
        "employment dates",
        [job.dates for job in original.work_experience],
        [job.dates for job in rebuilt.work_experience],
        issues,
    )
    _set_mismatches(
        "degrees",
        [item.degree for item in original.education],
        [item.degree for item in rebuilt.education],
        issues,
    )
    _set_mismatches(
        "institutions",
        [item.institution for item in original.education],
        [item.institution for item in rebuilt.education],
        issues,
    )
    _set_mismatches(
        "education dates",
        [item.dates for item in original.education],
        [item.dates for item in rebuilt.education],
        issues,
    )
    _set_mismatches(
        "certifications",
        original.certifications,
        rebuilt.certifications,
        issues,
    )
    _set_mismatches(
        "projects",
        [project.name for project in original.projects],
        [project.name for project in rebuilt.projects],
        issues,
    )

    rebuilt_text = render_ats_text(rebuilt)
    original_numbers = _numbers(original_text)
    new_numbers = _numbers(rebuilt_text) - original_numbers
    if new_numbers:
        issues.append(
            "Truthfulness: new numeric claims not found in the original CV: "
            + ", ".join(sorted(new_numbers))
        )

    for skill in rebuilt.skills:
        if not skill.strip():
            continue
        if any(
            _contains_alias(original_text, alias) for alias in _skill_aliases(skill)
        ):
            continue
        issues.append(
            f"Truthfulness: new skill not present in the original CV: {skill}"
        )

    for certification in rebuilt.certifications:
        if _norm(certification) and not _contains_alias(
            original_text, certification
        ):
            issues.append(
                "Truthfulness: new certification not present in the original CV: "
                f"{certification}"
            )

    return issues


def completeness_issues(original: CVData, rebuilt: CVData) -> list[str]:
    issues: list[str] = []
    checks = (
        ("work experience", len(original.work_experience), len(rebuilt.work_experience)),
        ("education", len(original.education), len(rebuilt.education)),
        ("certifications", len(original.certifications), len(rebuilt.certifications)),
        ("projects", len(original.projects), len(rebuilt.projects)),
    )
    for label, original_count, rebuilt_count in checks:
        if original_count != rebuilt_count:
            issues.append(
                f"Completeness: {label} count changed from {original_count} to "
                f"{rebuilt_count}."
            )
    if original.summary.strip() and not rebuilt.summary.strip():
        issues.append("Completeness: the professional summary was dropped.")
    if original.skills and not rebuilt.skills:
        issues.append("Completeness: all skills were dropped.")
    if original.languages and not rebuilt.languages:
        issues.append("Completeness: all languages were dropped.")
    return issues


def verify_rewrite(
    original: CVData,
    rebuilt: CVData,
    job: JobAnalysis,
    *,
    match_score_before: int | None = None,
    original_raw_text: str = "",
    max_rewrite_loops: int = 2,
) -> VerificationResult:
    """Run every gate and return structured feedback for the rewrite loop."""
    issues = truthfulness_issues(original, rebuilt, original_raw_text)
    completeness = completeness_issues(original, rebuilt)
    issues.extend(completeness)

    change_fraction = compute_change_fraction(original, rebuilt)
    summary_changed = _norm(original.summary) != _norm(rebuilt.summary)
    if change_fraction < 0.40:
        issues.append(
            "Change: fewer than 40% of bullets were materially rewritten "
            f"({change_fraction:.0%} changed)."
        )
    if original.summary.strip() and not summary_changed:
        issues.append("Change: the professional summary is unchanged.")

    before_plan = build_match_plan(original, job)
    before = (
        before_plan.match_score_before
        if match_score_before is None
        else match_score_before
    )
    after = compute_match_score(rebuilt, job)
    has_terms = bool(
        before_plan.supported_keywords or before_plan.unsupported_keywords
    )
    if has_terms and before < 100 and after <= before:
        issues.append(
            "Coverage: the job-description match score did not improve "
            f"({before} -> {after})."
        )

    return VerificationResult(
        issues=issues,
        score_after=after,
        change_fraction=change_fraction,
        summary_changed=summary_changed,
        truthfulness_ok=not any(
            issue.startswith("Truthfulness:") for issue in issues
        ),
        coverage_ok=not any(issue.startswith("Coverage:") for issue in issues),
        change_ok=not any(issue.startswith("Change:") for issue in issues),
        completeness_ok=not completeness,
    )
