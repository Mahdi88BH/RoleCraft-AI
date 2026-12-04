"""PDF text extraction with multi-column ordering and optional OCR."""

from __future__ import annotations

import io
import logging
import os
from typing import Any

logger = logging.getLogger(__name__)

LOW_TEXT_THRESHOLD = 200


class ExtractionError(RuntimeError):
    """Raised when a PDF cannot be turned into meaningful text."""


def _group_words_to_text(words: list[dict[str, Any]], tolerance: float = 3.0) -> str:
    lines: list[dict[str, Any]] = []
    for word in sorted(words, key=lambda item: (float(item["top"]), float(item["x0"]))):
        top = float(word["top"])
        if not lines or abs(top - lines[-1]["top"]) > tolerance:
            lines.append({"top": top, "words": [word]})
        else:
            lines[-1]["words"].append(word)
    return "\n".join(
        " ".join(
            str(word["text"])
            for word in sorted(line["words"], key=lambda item: float(item["x0"]))
        )
        for line in lines
    )


def _extract_page_text(page: Any) -> str:
    """Prefer a left-column then right-column reading order for 2 columns."""
    try:
        words = page.extract_words(
            x_tolerance=2,
            y_tolerance=3,
            keep_blank_chars=False,
            use_text_flow=False,
        )
    except Exception:  # noqa: BLE001 - fall back to pdfplumber's own text
        return page.extract_text() or ""

    if len(words) < 20:
        return page.extract_text() or ""

    width = float(page.width)
    left = [word for word in words if float(word["x1"]) <= width * 0.48]
    right = [word for word in words if float(word["x0"]) >= width * 0.52]
    middle = [word for word in words if word not in left and word not in right]
    minimum_column_words = max(10, int(len(words) * 0.2))

    if (
        len(left) >= minimum_column_words
        and len(right) >= minimum_column_words
        and len(middle) <= max(5, int(len(words) * 0.05))
    ):
        logger.info(
            "Detected two-column PDF page (%d left, %d right words).",
            len(left),
            len(right),
        )
        return f"{_group_words_to_text(left)}\n\n{_group_words_to_text(right)}"
    return page.extract_text() or ""


def _extract_with_pdfplumber(pdf_bytes: bytes) -> tuple[str, str]:
    import pdfplumber

    pages: list[str] = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            text = _extract_page_text(page).strip()
            if text:
                pages.append(text)
    return "\n\n".join(pages).strip(), "pdfplumber"


def _extract_with_pypdf(pdf_bytes: bytes) -> tuple[str, str]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(pdf_bytes))
    pages = [(page.extract_text() or "").strip() for page in reader.pages]
    return "\n\n".join(page for page in pages if page).strip(), "pypdf"


def _ocr_pdf(pdf_bytes: bytes) -> tuple[str, str]:
    try:
        import pytesseract
        from pdf2image import convert_from_bytes
    except ImportError as exc:
        raise ExtractionError(
            "Scanned PDF: OCR unavailable (pytesseract or pdf2image is not "
            "installed)."
        ) from exc

    languages = os.getenv("OCR_LANGS", "eng+fra").strip() or "eng+fra"
    try:
        images = convert_from_bytes(pdf_bytes, dpi=300)
    except Exception as exc:  # noqa: BLE001 - poppler missing or bad PDF
        raise ExtractionError(f"Scanned PDF: OCR failed to rasterise ({exc}).") from exc

    try:
        text = "\n".join(
            pytesseract.image_to_string(image, lang=languages).strip()
            for image in images
        ).strip()
    except Exception as exc:  # noqa: BLE001 - tesseract missing or bad language
        raise ExtractionError(f"Scanned PDF: OCR failed ({exc}).") from exc

    if len(text) < 20:
        raise ExtractionError(
            "Scanned PDF: OCR failed to recover readable text. Upload a "
            "text-based PDF or a clearer scan."
        )
    return text, "ocr"


def extract_cv_text(pdf_bytes: bytes) -> tuple[str, str]:
    """Extract text, fall back between engines, then OCR short/scanned PDFs."""
    if not pdf_bytes:
        raise ExtractionError("No PDF data received.")

    best_text = ""
    errors: list[str] = []
    for extractor in (_extract_with_pdfplumber, _extract_with_pypdf):
        try:
            text, method = extractor(pdf_bytes)
        except Exception as exc:  # noqa: BLE001 - try the next extractor
            errors.append(f"{extractor.__name__}: {exc}")
            continue
        if len(text) > len(best_text):
            best_text = text
        if len(text) >= LOW_TEXT_THRESHOLD:
            return text, method

    if best_text and len(best_text) >= LOW_TEXT_THRESHOLD:
        return best_text, "fallback"

    # Short text usually means a scanned or image-only PDF.
    try:
        return _ocr_pdf(pdf_bytes)
    except ExtractionError as exc:
        detail = f" {exc}" if str(exc) else ""
        if errors:
            detail = f"{detail} Extractor errors: {'; '.join(errors)}"
        raise ExtractionError(
            "Scanned PDF: OCR failed to recover enough text." + detail
        ) from exc
