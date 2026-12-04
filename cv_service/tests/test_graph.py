import json
from pathlib import Path

from graph import compiled_graph

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def test_graph_runs_full_pipeline_with_fake_llms(
    fake_llms, monkeypatch, base_cv, target_job
):
    captured = {}

    def fake_insert_session(**kwargs):
        captured.update(kwargs)
        return 1

    monkeypatch.setattr("graph.insert_session", fake_insert_session)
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
    assert result["status"] == "completed"
    assert result["session_id"] == 1
    assert result["match_score_before"] < result["match_score_after"]
    assert "Jane Doe" in result["ats_output"]
    assert "Kubernetes" in result["ats_output"]
    assert result["original_ats_output"]
    assert "Kubernetes" not in result["original_ats_output"]
    assert result["output_pdf_bytes"].startswith(b"%PDF")
    assert result["output_docx_bytes"].startswith(b"PK")
    assert captured["pdf_bytes"].startswith(b"%PDF")
    assert captured["status"] == "completed"
    assert captured["changes_summary"]
    assert json.loads(captured["rebuilt_cv"])["name"] == "Jane Doe"
    assert any("Kubernetes" in item for item in result["changes_summary"])
