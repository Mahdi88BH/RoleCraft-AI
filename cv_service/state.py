"""Typed state and validated data models shared by the LangGraph workflow."""

from __future__ import annotations

import re
from typing import Any, TypedDict

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _clean_item(value: str) -> str:
    """Strip whitespace and common leading bullet characters from an item."""
    return value.strip().lstrip("-*•–—").strip()


def _as_str_list(value: Any) -> list[str]:
    """Coerce LLM output into a list of strings (newlines, semicolons, commas)."""
    if value is None:
        return []
    if isinstance(value, str):
        if "\n" in value or "\r" in value or ";" in value:
            parts = re.split(r"[\r\n;]+", value)
        elif "," in value:
            parts = value.split(",")
        else:
            parts = [value]
        return [cleaned for part in parts if (cleaned := _clean_item(part))]
    if isinstance(value, (list, tuple, set)):
        return [
            cleaned
            for item in value
            if (cleaned := _clean_item(str(item)))
        ]
    cleaned = _clean_item(str(value))
    return [cleaned] if cleaned else []


def _as_bullet_list(value: Any) -> list[str]:
    """Coerce LLM output into a list of experience bullet points."""
    if value is None:
        return []
    if isinstance(value, str):
        parts = re.split(r"[\r\n]+", value)
        if len(parts) == 1 and "•" in value:
            parts = value.split("•")
        return [cleaned for part in parts if (cleaned := _clean_item(part))]
    if isinstance(value, (list, tuple, set)):
        return [
            cleaned
            for item in value
            if (cleaned := _clean_item(str(item)))
        ]
    cleaned = _clean_item(str(value))
    return [cleaned] if cleaned else []


def _as_dict_list(value: Any) -> list[dict[str, Any]]:
    """Coerce a single object or None into a list of objects."""
    if value is None:
        return []
    if isinstance(value, BaseModel):
        return [value.model_dump()]
    if isinstance(value, dict):
        return [value]
    if isinstance(value, (list, tuple)):
        items: list[dict[str, Any]] = []
        for item in value:
            if isinstance(item, BaseModel):
                items.append(item.model_dump())
            elif isinstance(item, dict):
                items.append(item)
        return items
    return []


def _as_mapping(value: Any) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {
        str(key): str(item)
        for key, item in value.items()
        if str(key).strip() and str(item).strip()
    }


class WorkExperience(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str = ""
    company: str = ""
    dates: str = ""
    bullet_points: list[str] = Field(default_factory=list)

    @field_validator("title", "company", "dates", mode="before")
    @classmethod
    def _strings(cls, value: Any) -> str:
        return "" if value is None else str(value)

    @field_validator("bullet_points", mode="before")
    @classmethod
    def _bullets(cls, value: Any) -> list[str]:
        return _as_bullet_list(value)


class EducationItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    degree: str = ""
    institution: str = ""
    dates: str = ""
    details: str = ""

    @field_validator("degree", "institution", "dates", "details", mode="before")
    @classmethod
    def _strings(cls, value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, (list, tuple, set)):
            return "; ".join(str(item) for item in value if str(item).strip())
        return str(value)


class Project(BaseModel):
    model_config = ConfigDict(extra="ignore")

    name: str = ""
    description: str = ""
    bullet_points: list[str] = Field(default_factory=list)
    links: list[str] = Field(default_factory=list)

    @field_validator("name", "description", mode="before")
    @classmethod
    def _strings(cls, value: Any) -> str:
        return "" if value is None else str(value)

    @field_validator("bullet_points", mode="before")
    @classmethod
    def _bullets(cls, value: Any) -> list[str]:
        return _as_bullet_list(value)

    @field_validator("links", mode="before")
    @classmethod
    def _links(cls, value: Any) -> list[str]:
        return _as_str_list(value)


class LanguageItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    language: str = ""
    proficiency: str = ""

    @field_validator("language", "proficiency", mode="before")
    @classmethod
    def _strings(cls, value: Any) -> str:
        return "" if value is None else str(value)


class CVData(BaseModel):
    """Structured representation of a CV, validated after every LLM call."""

    model_config = ConfigDict(extra="ignore")

    name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    linkedin: str = ""
    links: list[str] = Field(default_factory=list)
    summary: str = ""
    work_experience: list[WorkExperience] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    languages: list[LanguageItem] = Field(default_factory=list)

    @field_validator(
        "name", "email", "phone", "location", "linkedin", "summary", mode="before"
    )
    @classmethod
    def _strings(cls, value: Any) -> str:
        return "" if value is None else str(value)

    @field_validator("work_experience", mode="before")
    @classmethod
    def _work(cls, value: Any) -> list[dict[str, Any]]:
        return _as_dict_list(value)

    @field_validator("education", mode="before")
    @classmethod
    def _education(cls, value: Any) -> list[dict[str, Any]]:
        return _as_dict_list(value)

    @field_validator("projects", mode="before")
    @classmethod
    def _projects(cls, value: Any) -> list[dict[str, Any]]:
        return _as_dict_list(value)

    @field_validator("languages", mode="before")
    @classmethod
    def _languages(cls, value: Any) -> list[dict[str, Any]]:
        return _as_dict_list(value)

    @field_validator("skills", "certifications", "links", mode="before")
    @classmethod
    def _lists(cls, value: Any) -> list[str]:
        return _as_str_list(value)


class JobAnalysis(BaseModel):
    """Structured analysis of the target job description."""

    model_config = ConfigDict(extra="ignore")

    key_requirements: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    must_have_skills: list[str] = Field(default_factory=list)
    nice_to_have: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    seniority: str = ""
    job_title: str = ""
    industry: str = ""

    @field_validator("seniority", "job_title", "industry", mode="before")
    @classmethod
    def _string(cls, value: Any) -> str:
        return "" if value is None else str(value)

    @field_validator(
        "key_requirements",
        "keywords",
        "must_have_skills",
        "nice_to_have",
        "responsibilities",
        mode="before",
    )
    @classmethod
    def _lists(cls, value: Any) -> list[str]:
        return _as_str_list(value)


class MatchPlan(BaseModel):
    """Deterministic keyword match plan for a CV/JD pair."""

    model_config = ConfigDict(extra="ignore")

    keywords_to_emphasise: list[str] = Field(default_factory=list)
    supported_keywords: list[str] = Field(default_factory=list)
    unsupported_keywords: list[str] = Field(default_factory=list)
    evidence_map: dict[str, str] = Field(default_factory=dict)
    present_keywords: list[str] = Field(default_factory=list)
    match_score_before: int = 0

    @field_validator(
        "keywords_to_emphasise",
        "supported_keywords",
        "unsupported_keywords",
        "present_keywords",
        mode="before",
    )
    @classmethod
    def _lists(cls, value: Any) -> list[str]:
        return _as_str_list(value)

    @field_validator("evidence_map", mode="before")
    @classmethod
    def _evidence(cls, value: Any) -> dict[str, str]:
        return _as_mapping(value)


class SummaryRewrite(BaseModel):
    model_config = ConfigDict(extra="ignore")
    summary: str = ""

    @field_validator("summary", mode="before")
    @classmethod
    def _string(cls, value: Any) -> str:
        return "" if value is None else str(value)


class BulletsRewrite(BaseModel):
    model_config = ConfigDict(extra="ignore")
    bullet_points: list[str] = Field(default_factory=list)

    @field_validator("bullet_points", mode="before")
    @classmethod
    def _bullets(cls, value: Any) -> list[str]:
        return _as_bullet_list(value)


class SkillsRewrite(BaseModel):
    model_config = ConfigDict(extra="ignore")
    skills: list[str] = Field(default_factory=list)

    @field_validator("skills", mode="before")
    @classmethod
    def _skills(cls, value: Any) -> list[str]:
        return _as_str_list(value)


class CVState(TypedDict, total=False):
    """State carried through the LangGraph workflow."""

    # Input
    pdf_bytes: bytes
    original_filename: str
    job_description: str
    output_language: str

    # Extraction and parsing
    raw_cv_text: str
    extraction_method: str
    structured_cv: dict[str, Any]

    # Job analysis and matching
    job_analysis: dict[str, Any]
    match_plan: dict[str, Any]
    match_score_before: int
    match_score_after: int

    # Rewriting and verification
    rebuilt_cv: dict[str, Any]
    best_cv: dict[str, Any]
    best_score: int
    best_change_fraction: float
    best_issue_count: int
    best_rank: tuple[Any, ...]
    rewrite_feedback: list[str]
    rewrite_loop: int
    verification_issues: list[str]
    changes_summary: list[str]
    keywords_added: list[str]
    keywords_missing_unsupported: list[str]

    # Render output
    ats_output: str
    original_ats_output: str
    output_pdf_bytes: bytes
    output_docx_bytes: bytes

    # Persistence / response
    session_id: int | None
    status: str
    error: str | None
    warnings: list[str]
