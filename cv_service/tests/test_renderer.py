import io

from docx import Document

from state import CVData, EducationItem, LanguageItem, Project, WorkExperience
from renderer import (
    render_ats_text,
    render_docx,
    render_pdf,
    section_headings,
    verify_pdf_bytes,
)


def full_cv() -> CVData:
    return CVData(
        name="José García",
        email="jose@example.com",
        phone="+34 600 123 456",
        location="Madrid",
        linkedin="linkedin.com/in/jose",
        summary="Ingeniero de software con 7 años de experiencia.",
        work_experience=[
            WorkExperience(
                title="Senior Engineer",
                company="Acme",
                dates="2020 – Present",
                bullet_points=[
                    "Built APIs with Python.",
                    "Led migration from PostgreSQL 11 to 15.",
                ],
            )
        ],
        education=[
            EducationItem(
                degree="BSc Computer Science",
                institution="Universidad de Madrid",
                dates="2013 – 2016",
            )
        ],
        skills=["Python", "FastAPI", "PostgreSQL"],
        certifications=["AWS Certified"],
        projects=[
            Project(
                name="Open Source",
                description="Developer tooling",
                bullet_points=["Maintained a CLI used by 2,000 developers."],
            )
        ],
        languages=[
            LanguageItem(language="Español", proficiency="Native"),
            LanguageItem(language="Français", proficiency="B2"),
        ],
    )


def test_ats_render_has_all_sections_and_no_empty_placeholders():
    text = render_ats_text(full_cv())
    for heading in section_headings(full_cv()):
        assert heading in text
    assert "Not provided." not in text
    assert "•" in text


def test_pdf_is_selectable_and_preserves_unicode_content():
    cv = full_cv()
    pdf_bytes = render_pdf(cv)
    assert pdf_bytes.startswith(b"%PDF")
    text = verify_pdf_bytes(pdf_bytes, cv)
    assert "José García" in text
    assert "Ingeniero" in text
    assert "Français" in text


def test_docx_is_a_valid_editable_document():
    data = render_docx(full_cv())
    assert data.startswith(b"PK")
    document = Document(io.BytesIO(data))
    text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    assert "José García" in text
    assert "Work Experience" in text
    assert "Universidad de Madrid" in text
