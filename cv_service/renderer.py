"""Deterministic ATS text, PDF and DOCX rendering.

No LLM is involved here. The PDF is rendered with a bundled Unicode TTF so
accents, en-dashes and bullets survive, then re-extracted to prove it is not
empty or truncated.
"""

from __future__ import annotations

import io
import re
from pathlib import Path
from xml.sax.saxutils import escape

from docx import Document
from docx.shared import Pt
from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from state import CVData

ASSET_DIR = Path(__file__).resolve().parent / "assets"
SYSTEM_FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")

FONT_FILES = {
    "regular": (
        ASSET_DIR / "DejaVuSans.ttf",
        SYSTEM_FONT_DIR / "DejaVuSans.ttf",
    ),
    "bold": (
        ASSET_DIR / "DejaVuSans-Bold.ttf",
        SYSTEM_FONT_DIR / "DejaVuSans-Bold.ttf",
    ),
}
FONT_NAME = "CVDejaVu"
FONT_NAME_BOLD = "CVDejaVu-Bold"


class RendererError(RuntimeError):
    """Raised when a document cannot be rendered or verified."""


def _font_path(kind: str) -> Path:
    for candidate in FONT_FILES[kind]:
        if candidate.exists():
            return candidate
    raise RendererError(
        "No Unicode font was found. Install fonts-dejavu-core or keep "
        "cv_service/assets/DejaVuSans.ttf in the image."
    )


def _register_fonts() -> None:
    try:
        pdfmetrics.getFont(FONT_NAME)
        pdfmetrics.getFont(FONT_NAME_BOLD)
        return
    except Exception:  # noqa: BLE001 - not registered yet
        pass
    pdfmetrics.registerFont(TTFont(FONT_NAME, str(_font_path("regular"))))
    pdfmetrics.registerFont(TTFont(FONT_NAME_BOLD, str(_font_path("bold"))))


def normalize_text(value: str) -> str:
    """Normalize text for round-trip checks."""
    value = value.replace("\u00a0", " ")
    value = re.sub(r"\s+", " ", value)
    return value.strip().casefold()


def _contact_line(cv: CVData) -> str:
    parts = [
        cv.email,
        cv.phone,
        cv.location,
        cv.linkedin,
        *cv.links,
    ]
    return " | ".join(part for part in parts if part.strip())


def section_headings(cv: CVData) -> list[str]:
    """Return the headings that should exist for this CV."""
    headings: list[str] = []
    if cv.summary.strip():
        headings.append("Professional Summary")
    if cv.work_experience:
        headings.append("Work Experience")
    if cv.education:
        headings.append("Education")
    if cv.skills:
        headings.append("Skills")
    if cv.projects:
        headings.append("Projects")
    if cv.certifications:
        headings.append("Certifications")
    if cv.languages:
        headings.append("Languages")
    return headings


def _job_header(title: str, company: str, dates: str) -> str:
    header = " — ".join(part for part in (title, company) if part)
    if dates:
        header = f"{header} ({dates})" if header else dates
    return header


def all_bullets(cv: CVData) -> list[str]:
    bullets: list[str] = []
    for job in cv.work_experience:
        bullets.extend(job.bullet_points)
    for project in cv.projects:
        bullets.extend(project.bullet_points)
    return [bullet for bullet in bullets if bullet.strip()]


def render_ats_text(cv: CVData) -> str:
    """Render verified structured data as deterministic ATS plain text."""
    lines: list[str] = []
    if cv.name:
        lines.append(cv.name)
    contact = _contact_line(cv)
    if contact:
        lines.append(contact)

    if cv.summary.strip():
        lines.extend(["", "Professional Summary", cv.summary.strip()])

    if cv.work_experience:
        lines.extend(["", "Work Experience"])
        for job in cv.work_experience:
            header = _job_header(job.title, job.company, job.dates)
            if header:
                lines.append(header)
            for bullet in job.bullet_points:
                if bullet.strip():
                    lines.append(f"• {bullet.strip()}")
            lines.append("")

    if cv.education:
        lines.extend(["", "Education"])
        for education in cv.education:
            header = _job_header(
                education.degree, education.institution, education.dates
            )
            if header:
                lines.append(header)
            if education.details.strip():
                lines.append(education.details.strip())
            lines.append("")

    if cv.skills:
        lines.extend(["", "Skills", ", ".join(cv.skills)])

    if cv.projects:
        lines.extend(["", "Projects"])
        for project in cv.projects:
            header = project.name
            if project.description:
                header = (
                    f"{header} — {project.description}"
                    if header
                    else project.description
                )
            if header:
                lines.append(header)
            for bullet in project.bullet_points:
                if bullet.strip():
                    lines.append(f"• {bullet.strip()}")
            for link in project.links:
                if link.strip():
                    lines.append(link.strip())
            lines.append("")

    if cv.certifications:
        lines.extend(["", "Certifications"])
        for certification in cv.certifications:
            lines.append(f"• {certification}")

    if cv.languages:
        lines.extend(["", "Languages"])
        for language in cv.languages:
            label = language.language
            if language.proficiency:
                label = f"{label} ({language.proficiency})"
            if label.strip():
                lines.append(label)

    result = "\n".join(lines)
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result.strip()


def _styles(font_size: float) -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    leading = font_size * 1.28
    return {
        "name": ParagraphStyle(
            "CVName",
            parent=base["Normal"],
            fontName=FONT_NAME_BOLD,
            fontSize=font_size + 5,
            leading=(font_size + 5) * 1.15,
            spaceAfter=2,
        ),
        "contact": ParagraphStyle(
            "CVContact",
            parent=base["Normal"],
            fontName=FONT_NAME,
            fontSize=max(font_size - 0.5, 8.5),
            leading=max(font_size - 0.5, 8.5) * 1.25,
            textColor="#333333",
            spaceAfter=4,
        ),
        "heading": ParagraphStyle(
            "CVHeading",
            parent=base["Normal"],
            fontName=FONT_NAME_BOLD,
            fontSize=font_size + 0.5,
            leading=(font_size + 0.5) * 1.2,
            spaceBefore=6,
            spaceAfter=2,
        ),
        "subheading": ParagraphStyle(
            "CVSubheading",
            parent=base["Normal"],
            fontName=FONT_NAME_BOLD,
            fontSize=font_size,
            leading=leading,
            spaceBefore=2,
            spaceAfter=1,
        ),
        "body": ParagraphStyle(
            "CVBody",
            parent=base["Normal"],
            fontName=FONT_NAME,
            fontSize=font_size,
            leading=leading,
            spaceAfter=1,
        ),
        "bullet": ParagraphStyle(
            "CVBullet",
            parent=base["Normal"],
            fontName=FONT_NAME,
            fontSize=font_size,
            leading=leading,
            leftIndent=12,
            bulletIndent=2,
            bulletFontName=FONT_NAME,
            bulletFontSize=font_size,
            spaceAfter=1,
        ),
    }


def _paragraph(text: str, style: ParagraphStyle, bullet: bool = False) -> Paragraph:
    return Paragraph(
        escape(text),
        style,
        bulletText="•" if bullet else None,
    )


def _build_pdf(cv: CVData, font_size: float) -> bytes:
    _register_fonts()
    styles = _styles(font_size)
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
        title=f"{cv.name} CV" if cv.name else "CV",
        author=cv.name or "",
    )

    story: list[object] = []
    if cv.name:
        story.append(_paragraph(cv.name, styles["name"]))
    contact = _contact_line(cv)
    if contact:
        story.append(_paragraph(contact, styles["contact"]))

    if cv.summary.strip():
        story.append(_paragraph("Professional Summary", styles["heading"]))
        story.append(_paragraph(cv.summary.strip(), styles["body"]))

    if cv.work_experience:
        story.append(_paragraph("Work Experience", styles["heading"]))
        for job in cv.work_experience:
            header = _job_header(job.title, job.company, job.dates)
            if header:
                story.append(_paragraph(header, styles["subheading"]))
            for bullet in job.bullet_points:
                if bullet.strip():
                    story.append(_paragraph(bullet.strip(), styles["bullet"], True))
            story.append(Spacer(1, 2))

    if cv.education:
        story.append(_paragraph("Education", styles["heading"]))
        for education in cv.education:
            header = _job_header(
                education.degree, education.institution, education.dates
            )
            if header:
                story.append(_paragraph(header, styles["subheading"]))
            if education.details.strip():
                story.append(_paragraph(education.details.strip(), styles["body"]))
            story.append(Spacer(1, 2))

    if cv.skills:
        story.append(_paragraph("Skills", styles["heading"]))
        story.append(_paragraph(", ".join(cv.skills), styles["body"]))

    if cv.projects:
        story.append(_paragraph("Projects", styles["heading"]))
        for project in cv.projects:
            header = project.name
            if project.description:
                header = (
                    f"{header} — {project.description}"
                    if header
                    else project.description
                )
            if header:
                story.append(_paragraph(header, styles["subheading"]))
            for bullet in project.bullet_points:
                if bullet.strip():
                    story.append(_paragraph(bullet.strip(), styles["bullet"], True))
            for link in project.links:
                if link.strip():
                    story.append(_paragraph(link.strip(), styles["body"]))
            story.append(Spacer(1, 2))

    if cv.certifications:
        story.append(_paragraph("Certifications", styles["heading"]))
        for certification in cv.certifications:
            story.append(_paragraph(certification, styles["bullet"], True))

    if cv.languages:
        story.append(_paragraph("Languages", styles["heading"]))
        for language in cv.languages:
            label = language.language
            if language.proficiency:
                label = f"{label} ({language.proficiency})"
            if label.strip():
                story.append(_paragraph(label, styles["body"]))

    document.build(story)
    return buffer.getvalue()


def _contains_bullet(text: str, bullet: str) -> bool:
    normalized = normalize_text(text)
    bullet_normalized = normalize_text(bullet)
    if bullet_normalized in normalized:
        return True
    # PDF extraction can insert line breaks in long bullets.  A distinctive
    # prefix is enough to prove the bullet made it into the document.
    prefix = bullet_normalized[:60]
    return bool(prefix) and prefix in normalized


def verify_pdf_bytes(pdf_bytes: bytes, cv: CVData) -> str:
    """Assert the PDF is selectable text and contains the expected content."""
    if not pdf_bytes.startswith(b"%PDF"):
        raise RendererError("The rendered PDF does not have a %PDF header.")
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception as exc:  # noqa: BLE001
        raise RendererError(f"Could not re-open the rendered PDF: {exc}") from exc

    normalized = normalize_text(text)
    if not normalized:
        raise RendererError("The rendered PDF contains no extractable text.")
    if cv.name and normalize_text(cv.name) not in normalized:
        raise RendererError("The rendered PDF is missing the candidate's name.")

    for heading in section_headings(cv):
        if normalize_text(heading) not in normalized:
            raise RendererError(
                f"The rendered PDF is missing the '{heading}' heading."
            )

    bullets = all_bullets(cv)
    if bullets:
        matched = sum(1 for bullet in bullets if _contains_bullet(text, bullet))
        ratio = matched / len(bullets)
        if ratio < 0.9:
            raise RendererError(
                "The rendered PDF did not preserve at least 90% of the bullets "
                f"({matched}/{len(bullets)} found)."
            )
    return text


def render_pdf(cv: CVData, *, verify: bool = True) -> bytes:
    """Render and verify a one-to-two-page selectable PDF."""
    last_pdf: bytes | None = None
    for font_size in (11.0, 10.5, 10.0, 9.5):
        pdf_bytes = _build_pdf(cv, font_size)
        try:
            pages = len(PdfReader(io.BytesIO(pdf_bytes)).pages)
        except Exception as exc:  # noqa: BLE001
            raise RendererError(f"Could not inspect the rendered PDF: {exc}") from exc
        last_pdf = pdf_bytes
        if pages <= 2:
            if verify:
                verify_pdf_bytes(pdf_bytes, cv)
            return pdf_bytes
    if last_pdf is None:
        raise RendererError("PDF rendering produced no output.")
    raise RendererError(
        "The CV is too long to fit in two A4 pages at the minimum font size."
    )


def render_docx(cv: CVData) -> bytes:
    """Render verified structured data as a simple editable DOCX."""
    document = Document()
    normal = document.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)

    if cv.name:
        paragraph = document.add_paragraph()
        run = paragraph.add_run(cv.name)
        run.bold = True
        run.font.size = Pt(16)
    contact = _contact_line(cv)
    if contact:
        document.add_paragraph(contact)

    if cv.summary.strip():
        document.add_heading("Professional Summary", level=1)
        document.add_paragraph(cv.summary.strip())

    if cv.work_experience:
        document.add_heading("Work Experience", level=1)
        for job in cv.work_experience:
            header = _job_header(job.title, job.company, job.dates)
            if header:
                paragraph = document.add_paragraph()
                paragraph.add_run(header).bold = True
            for bullet in job.bullet_points:
                if bullet.strip():
                    document.add_paragraph(bullet.strip(), style="List Bullet")

    if cv.education:
        document.add_heading("Education", level=1)
        for education in cv.education:
            header = _job_header(
                education.degree, education.institution, education.dates
            )
            if header:
                paragraph = document.add_paragraph()
                paragraph.add_run(header).bold = True
            if education.details.strip():
                document.add_paragraph(education.details.strip())

    if cv.skills:
        document.add_heading("Skills", level=1)
        document.add_paragraph(", ".join(cv.skills))

    if cv.projects:
        document.add_heading("Projects", level=1)
        for project in cv.projects:
            header = project.name
            if project.description:
                header = (
                    f"{header} — {project.description}"
                    if header
                    else project.description
                )
            if header:
                paragraph = document.add_paragraph()
                paragraph.add_run(header).bold = True
            for bullet in project.bullet_points:
                if bullet.strip():
                    document.add_paragraph(bullet.strip(), style="List Bullet")
            for link in project.links:
                if link.strip():
                    document.add_paragraph(link.strip())

    if cv.certifications:
        document.add_heading("Certifications", level=1)
        for certification in cv.certifications:
            document.add_paragraph(certification, style="List Bullet")

    if cv.languages:
        document.add_heading("Languages", level=1)
        for language in cv.languages:
            label = language.language
            if language.proficiency:
                label = f"{label} ({language.proficiency})"
            if label.strip():
                document.add_paragraph(label)

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()
