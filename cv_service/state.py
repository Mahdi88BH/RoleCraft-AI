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
    if isinstance(value, dict):
        return [value]
    if isinstance(value, (list, tuple)):
        return [item for item in value if isinstance(item, dict)]
    return []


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


class CVData(BaseModel):
    """Structured representation of a CV, validated after every LLM call."""

    model_config = ConfigDict(extra="ignore")

    name: str = ""
    email: str = ""
    phone: str = ""
    location: str = ""
    summary: str = ""
    work_experience: list[WorkExperience] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)

    @field_validator("name", "email", "phone", "location", "summary", mode="before")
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

    @field_validator("skills", "certifications", mode="before")
    @classmethod
    def _lists(cls, value: Any) -> list[str]:
        return _as_str_list(value)


class JobAnalysis(BaseModel):
    """Structured analysis of the target job description."""

    model_config = ConfigDict(extra="ignore")

    key_requirements: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    must_have_skills: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    seniority: str = ""

    @field_validator("seniority", mode="before")
    @classmethod
    def _string(cls, value: Any) -> str:
        return "" if value is None else str(value)

    @field_validator(
        "key_requirements",
        "keywords",
        "must_have_skills",
        "responsibilities",
        mode="before",
    )
    @classmethod
    def _lists(cls, value: Any) -> list[str]:
        return _as_str_list(value)


class CVState(TypedDict, total=False):
    """State carried through the LangGraph nodes."""

    pdf_bytes: bytes
    original_filename: str
    raw_cv_text: str
    structured_cv: dict[str, Any]
    job_description: str
    job_analysis: dict[str, Any]
    rebuilt_cv: str
    ats_output: str
    session_id: int | None
    status: str
    error: str | None
    warnings: list[str]
