from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SERVICE_DIR = Path(__file__).resolve().parents[1]
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

from gap_analysis import build_match_plan  # noqa: E402
from state import (  # noqa: E402
    BulletsRewrite,
    CVData,
    EducationItem,
    JobAnalysis,
    LanguageItem,
    SkillsRewrite,
    SummaryRewrite,
    WorkExperience,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def base_cv() -> CVData:
    return CVData(
        name="Jane Doe",
        email="jane.doe@example.com",
        phone="+1 555 0100",
        location="New York, NY",
        linkedin="linkedin.com/in/janedoe",
        summary=(
            "Backend engineer with 6 years of experience building reliable APIs "
            "and data pipelines. Comfortable with Python, PostgreSQL and Docker."
        ),
        work_experience=[
            WorkExperience(
                title="Senior Software Engineer",
                company="Acme Corp",
                dates="Jan 2021 - Present",
                bullet_points=[
                    "Built REST APIs with Python and FastAPI serving 5 internal teams.",
                    "Led migration from PostgreSQL 11 to PostgreSQL 15 with zero downtime.",
                    "Automated deployments with Docker and CI/CD, cutting release time by 40%.",
                    "Mentored 3 junior engineers and reviewed production code.",
                ],
            ),
            WorkExperience(
                title="Software Engineer",
                company="Beta Labs",
                dates="Jun 2018 - Dec 2020",
                bullet_points=[
                    "Developed internal tools with Python and Flask for 200 employees.",
                    "Improved SQL query performance and reduced reporting latency by 30%.",
                ],
            ),
        ],
        education=[
            EducationItem(
                degree="BSc Computer Science",
                institution="State University",
                dates="2014 - 2018",
            )
        ],
        skills=[
            "Python",
            "FastAPI",
            "Flask",
            "PostgreSQL",
            "SQL",
            "Docker",
            "CI/CD",
            "Git",
        ],
        certifications=["AWS Certified Developer - Associate"],
        languages=[
            LanguageItem(language="English", proficiency="Native"),
            LanguageItem(language="Spanish", proficiency="B2"),
        ],
    )


@pytest.fixture
def target_job() -> JobAnalysis:
    return JobAnalysis(
        key_requirements=[
            "Build REST APIs",
            "Improve reliability",
            "Work with Docker and Kubernetes",
        ],
        keywords=["Python", "FastAPI", "PostgreSQL", "Docker", "Kubernetes", "CI/CD"],
        must_have_skills=["Python", "FastAPI", "PostgreSQL", "Docker", "Kubernetes"],
        nice_to_have=["GraphQL"],
        responsibilities=["Lead code reviews", "Mentor engineers"],
        seniority="senior",
        job_title="Senior Backend Engineer",
        industry="Software",
    )


class _StructuredRunnable:
    def __init__(self, owner: "_FakeLLM", schema: type) -> None:
        self.owner = owner
        self.schema = schema

    def invoke(self, messages):
        return self.owner.respond(self.schema, messages)


class _FakeLLM:
    def with_structured_output(self, schema: type) -> _StructuredRunnable:
        return _StructuredRunnable(self, schema)

    def invoke(self, messages):
        return self.respond(dict, messages)

    def respond(self, schema: type, messages):
        raise NotImplementedError


class FakeExtractLLM(_FakeLLM):
    def __init__(self, cv: CVData, job: JobAnalysis) -> None:
        self.cv = cv
        self.job = job

    def respond(self, schema: type, messages):
        if schema is CVData:
            return CVData.model_validate(self.cv.model_dump())
        if schema is JobAnalysis:
            return JobAnalysis.model_validate(self.job.model_dump())
        raise AssertionError(f"Unexpected extraction schema: {schema}")


class FakeRewriteLLM(_FakeLLM):
    def respond(self, schema: type, messages):
        human = messages[-1][1] if isinstance(messages[-1], tuple) else str(messages[-1])
        if schema is SummaryRewrite:
            return SummaryRewrite(
                summary=(
                    "Backend engineer with 6 years of experience delivering reliable "
                    "Python and PostgreSQL systems for internal teams."
                )
            )
        if schema is BulletsRewrite:
            import re

            payload = json.loads(human.split("JOB:\n", 1)[1])
            bullets = payload.get("bullet_points") or []
            rewritten = []
            for bullet in bullets:
                numbers = re.findall(r"\d[\d,.]*(?:\s?%|\s?(?:k|m|bn|x)\b)?", bullet)
                if numbers:
                    rewritten.append(
                        "Improved delivery reliability for "
                        + ", ".join(numbers)
                        + "."
                    )
                else:
                    rewritten.append(
                        "Improved delivery reliability and documentation."
                    )
            return BulletsRewrite(bullet_points=rewritten)
        if schema is SkillsRewrite:
            skills = json.loads(human.split("ORIGINAL SKILLS:\n", 1)[1])
            values = list(skills)
            if "Kubernetes" not in values:
                values.insert(0, "Kubernetes")
            return SkillsRewrite(skills=values)
        raise AssertionError(f"Unexpected rewrite schema: {schema}")


@pytest.fixture
def fake_llms(base_cv, target_job, monkeypatch):
    from graph import clear_llm_override, set_llm_override

    set_llm_override("extract", FakeExtractLLM(base_cv, target_job))
    set_llm_override("rewrite", FakeRewriteLLM())
    monkeypatch.setenv("MAX_REWRITE_LOOPS", "2")
    yield
    clear_llm_override()


@pytest.fixture
def match_plan(base_cv, target_job):
    return build_match_plan(base_cv, target_job)
