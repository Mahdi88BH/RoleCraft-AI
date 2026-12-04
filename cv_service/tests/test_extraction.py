from pathlib import Path

from extraction import extract_cv_text

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def test_single_column_pdf_extracts_text():
    text, method = extract_cv_text((FIXTURES / "jane_single.pdf").read_bytes())
    assert method.startswith("pdfplumber")
    assert "Jane Doe" in text
    assert "PostgreSQL 15" in text


def test_two_column_pdf_extracts_both_columns():
    text, _ = extract_cv_text((FIXTURES / "sam_two_column.pdf").read_bytes())
    assert "Sam Rivera" in text
    assert "Tableau" in text
    assert "Bluebird" in text
    assert text.index("Skills") < text.index("Work Experience")


def test_accented_and_non_latin_pdf_extracts_text():
    text, _ = extract_cv_text((FIXTURES / "amara_accents.pdf").read_bytes())
    assert "Amara" in text
    assert "Ingénieure" in text or "Université" in text
    assert "Français" in text
