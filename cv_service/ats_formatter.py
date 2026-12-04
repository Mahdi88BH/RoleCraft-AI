"""ATS-safe text helpers.

The final text is rendered deterministically from verified structured data.
The sanitizer remains available for callers that still receive raw model text.
"""

from __future__ import annotations

import re

from renderer import render_ats_text
from state import CVData

REQUIRED_HEADINGS = (
    "Professional Summary",
    "Work Experience",
    "Education",
    "Skills",
)

ALL_HEADINGS = REQUIRED_HEADINGS + ("Certifications",)


def sanitize_ats_output(text: str) -> str:
    """Normalise arbitrary model output into plain, ATS-friendly text."""
    if not text:
        return ""

    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"```(?:[a-zA-Z0-9_-]+)?", "", text)
    text = re.sub(r"<[^>]+>", "", text)

    cleaned_lines: list[str] = []
    for raw_line in text.split("\n"):
        line = raw_line.rstrip()
        stripped = line.strip()

        if stripped.startswith("|") or stripped.count("|") >= 2:
            continue
        if re.fullmatch(r"[-=_]{3,}", stripped):
            continue

        line = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", line)
        line = re.sub(r"^#{1,6}\s*", "", line)
        line = line.replace("**", "").replace("__", "")
        line = re.sub(r"^\s*[*\-–—]\s+", "• ", line)
        cleaned_lines.append(line)

    result = "\n".join(cleaned_lines)
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result.strip()


def render_structured_cv(cv: CVData) -> str:
    """Deterministically render structured CV data as ATS plain text."""
    return render_ats_text(cv)


def ensure_ats_output(text: str, cv: CVData) -> str:
    """Backward-compatible guard that falls back to deterministic rendering."""
    cleaned = sanitize_ats_output(text)
    lowered = cleaned.lower()
    missing = [
        heading for heading in REQUIRED_HEADINGS if heading.lower() not in lowered
    ]
    if not cleaned or missing:
        return render_structured_cv(cv)
    return cleaned
