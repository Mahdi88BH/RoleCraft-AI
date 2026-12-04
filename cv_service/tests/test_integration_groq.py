import os
from pathlib import Path

import pytest

from graph import compiled_graph

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.mark.skipif(
    not (os.getenv("GROQ_API_KEY") and os.getenv("RUN_GROQ_INTEGRATION") == "1"),
    reason="Set GROQ_API_KEY and RUN_GROQ_INTEGRATION=1 to run live Groq tests.",
)
def test_live_groq_rebuilds_cv_with_pdf_and_docx():
    result = compiled_graph.invoke(
        {
            "pdf_bytes": (FIXTURES / "jane_single.pdf").read_bytes(),
            "original_filename": "jane_single.pdf",
            "job_description": (FIXTURES / "job_backend.txt").read_text(
                encoding="utf-8"
            ),
            "output_language": "",
            "status": "processing",
            "warnings": [],
            "error": None,
        }
    )
    assert result.get("error") is None
    assert result["status"] in {"completed", "completed_with_warnings"}
    assert "Jane Doe" in result["ats_output"]
    assert result["output_pdf_bytes"].startswith(b"%PDF")
    assert result["output_docx_bytes"].startswith(b"PK")
