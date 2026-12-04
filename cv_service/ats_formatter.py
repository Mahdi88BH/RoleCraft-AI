"""ATS-safe formatting helpers.

The LLM is asked to follow the ATS rules directly, but these deterministic
helpers guarantee a clean result even if the model returns messy markdown.
"""

from __future__ import annotations

import re

from state import CVData

REQUIRED_HEADINGS = (
    "Professional Summary",
    "Work Experience",
    "Education",
    "Skills",
)

ALL_HEADINGS = REQUIRED_HEADINGS + ("Certifications",)


def sanitize_ats_output(text: str) -> str:
    """Normalise model output into plain, ATS-friendly text."""
    if not text:
        return ""

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"```(?:[a-zA-Z0-9_-]+)?", "", text)
    text = re.sub(r"<[^>]+>", "", text)

    cleaned_lines: list[str] = []
    for raw_line in text.split("\n"):
        line = raw_line.rstrip()
        stripped = line.strip()

        # Drop markdown table rows and horizontal rules.
        if stripped.startswith("|") or stripped.count("|") >= 2:
            continue
        if re.fullmatch(r"[-=_]{3,}", stripped):
            continue

        # Flatten markdown links to their visible text.
        line = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", line)

        # Remove heading hashes and emphasis markers.
        line = re.sub(r"^#{1,6}\s*", "", line)
        line = line.replace("**", "").replace("__", "")

        # Normalise bullets to the ATS-friendly bullet character.
        line = re.sub(r"^\s*[*\-–—]\s+", "• ", line)
        cleaned_lines.append(line)

    result = "\n".join(cleaned_lines)
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result.strip()


def render_structured_cv(cv: CVData) -> str:
    """Deterministically render structured CV data as ATS plain text."""
    lines: list[str] = []

    if cv.name:
        lines.append(cv.name)
    contact = " | ".join(
        part for part in (cv.email, cv.phone, cv.location) if part
    )
    if contact:
        lines.append(contact)

    lines.extend(["", "Professional Summary", cv.summary or "Not provided."])

    lines.extend(["", "Work Experience"])
    if cv.work_experience:
        for job in cv.work_experience:
            header = " — ".join(
                part for part in (job.title, job.company) if part
            )
            if job.dates:
                header = f"{header} ({job.dates})" if header else job.dates
            if header:
                lines.append(header)
            for bullet in job.bullet_points:
                lines.append(f"• {bullet}")
            lines.append("")
    else:
        lines.append("Not provided.")

    lines.extend(["", "Education"])
    if cv.education:
        for education in cv.education:
            header = " — ".join(
                part
                for part in (education.degree, education.institution)
                if part
            )
            if education.dates:
                header = (
                    f"{header} ({education.dates})" if header else education.dates
                )
            if header:
                lines.append(header)
            if education.details:
                lines.append(education.details)
            lines.append("")
    else:
        lines.append("Not provided.")

    lines.extend(["", "Skills"])
    lines.append(", ".join(cv.skills) if cv.skills else "Not provided.")

    lines.extend(["", "Certifications"])
    if cv.certifications:
        for certification in cv.certifications:
            lines.append(f"• {certification}")
    else:
        lines.append("Not provided.")

    return sanitize_ats_output("\n".join(lines))


def ensure_ats_output(text: str, cv: CVData) -> str:
    """Validate model output and fall back to the deterministic renderer."""
    cleaned = sanitize_ats_output(text)
    lowered = cleaned.lower()
    missing = [
        heading for heading in REQUIRED_HEADINGS if heading.lower() not in lowered
    ]
    if not cleaned or missing:
        return render_structured_cv(cv)
    return cleaned
