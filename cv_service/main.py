"""FastAPI entry point for the CV Rebuilder service."""

from __future__ import annotations

import io
import json
import logging
import os
import re
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from db import (
    get_session,
    get_session_document,
    init_db,
    list_sessions,
    ping_db,
)
from graph import compiled_graph
from renderer import render_ats_text, render_docx, render_pdf
from state import CVData

load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s - %(message)s",
)
logger = logging.getLogger(__name__)

MAX_PDF_BYTES = 20 * 1024 * 1024


class RebuildResponse(BaseModel):
    session_id: int | None = None
    status: str
    ats_output: str
    original_ats_output: str = ""
    warning: str | None = None
    error: str | None = None
    match_score_before: int | None = None
    match_score_after: int | None = None
    changes_summary: list[str] = Field(default_factory=list)
    keywords_added: list[str] = Field(default_factory=list)
    keywords_missing_unsupported: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class SessionSummary(BaseModel):
    id: int
    created_at: str | None = None
    original_filename: str | None = None
    status: str | None = None
    match_score_before: int | None = None
    match_score_after: int | None = None


class SessionListResponse(BaseModel):
    sessions: list[SessionSummary]


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting cv_service.")
    try:
        await run_in_threadpool(init_db)
    except Exception:  # noqa: BLE001 - keep the API up so /health can report
        logger.exception(
            "Database initialisation failed; persistence will be unavailable."
        )
    yield
    logger.info("Stopping cv_service.")


app = FastAPI(
    title="CV Rebuilder Service",
    description="LangGraph workflow that tailors a CV truthfully and renders "
    "ATS-friendly PDF and DOCX documents.",
    version="2.0.0",
    lifespan=lifespan,
)


@app.get("/")
def root() -> dict[str, str]:
    return {"service": "cv_service", "docs": "/docs", "health": "/health"}


@app.get("/health")
def health() -> dict[str, Any]:
    database_ok = ping_db()
    return {
        "status": "ok" if database_ok else "degraded",
        "database": database_ok,
    }


@app.post("/rebuild-cv", response_model=RebuildResponse)
async def rebuild_cv(
    cv_file: UploadFile = File(...),
    job_description: str = Form(...),
    output_language: str = Form(default=""),
) -> RebuildResponse:
    """Run the LangGraph workflow over an uploaded PDF and job description."""
    filename = cv_file.filename or "uploaded_cv.pdf"

    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted.")

    content_type = (cv_file.content_type or "").lower()
    if content_type and content_type not in (
        "application/pdf",
        "application/octet-stream",
    ):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted.")

    description = (job_description or "").strip()
    if not description:
        raise HTTPException(
            status_code=400, detail="The job description must not be empty."
        )

    pdf_bytes = await cv_file.read()
    if not pdf_bytes:
        raise HTTPException(status_code=400, detail="The uploaded PDF is empty.")
    if len(pdf_bytes) > MAX_PDF_BYTES:
        raise HTTPException(
            status_code=413,
            detail="The uploaded PDF is larger than the 20 MB limit.",
        )
    if not pdf_bytes.lstrip().startswith(b"%PDF"):
        raise HTTPException(
            status_code=400,
            detail="The uploaded file does not look like a valid PDF.",
        )

    initial_state: dict[str, Any] = {
        "pdf_bytes": pdf_bytes,
        "original_filename": filename,
        "job_description": description,
        "output_language": (output_language or "").strip(),
        "status": "processing",
        "warnings": [],
        "error": None,
    }

    try:
        result = await run_in_threadpool(compiled_graph.invoke, initial_state)
    except Exception as exc:  # noqa: BLE001 - never expose a traceback
        logger.exception("The CV workflow crashed: %s", exc)
        raise HTTPException(
            status_code=500,
            detail="The CV rebuild workflow failed unexpectedly. Please try again.",
        ) from exc

    error = result.get("error")
    ats_output = result.get("ats_output") or ""
    status = result.get("status") or ("failed" if error else "completed")
    warnings = result.get("warnings") or []
    warning = "; ".join(warnings) if warnings else None

    if error and not ats_output:
        detail = error or "The CV workflow could not produce an ATS-ready CV."
        session_id = result.get("session_id")
        if session_id is not None:
            detail = f"{detail} (session #{session_id})"
        raise HTTPException(status_code=502, detail=detail)

    return RebuildResponse(
        session_id=result.get("session_id"),
        status=status,
        ats_output=ats_output,
        original_ats_output=result.get("original_ats_output") or "",
        warning=warning,
        error=error,
        match_score_before=result.get("match_score_before"),
        match_score_after=result.get("match_score_after"),
        changes_summary=result.get("changes_summary") or [],
        keywords_added=result.get("keywords_added") or [],
        keywords_missing_unsupported=(
            result.get("keywords_missing_unsupported") or []
        ),
        warnings=warnings,
    )


@app.get("/sessions", response_model=SessionListResponse)
def recent_sessions(
    limit: int = Query(default=20, ge=1, le=100),
) -> SessionListResponse:
    """Return recent sessions for the Streamlit sidebar."""
    try:
        sessions = list_sessions(limit)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Failed to list sessions: %s", exc)
        raise HTTPException(
            status_code=500, detail="Could not load session history."
        ) from exc
    return SessionListResponse(sessions=sessions)


@app.get("/sessions/{session_id}")
def session_detail(session_id: int) -> dict[str, Any]:
    """Return one stored session, including its generated ATS output."""
    try:
        session = get_session(session_id)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Failed to load session %s: %s", session_id, exc)
        raise HTTPException(
            status_code=500, detail="Could not load the requested session."
        ) from exc
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    structured = session.get("structured_cv")
    if isinstance(structured, dict):
        try:
            session["original_ats_output"] = render_ats_text(
                CVData.model_validate(structured)
            )
        except Exception:  # noqa: BLE001 - older sessions may be malformed
            session["original_ats_output"] = ""
    return session


def _download_name(original_filename: str | None, suffix: str) -> str:
    stem = Path(original_filename or "cv").stem or "cv"
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._") or "cv"
    return f"{safe[:80]}_tailored{suffix}"


def _load_rebuilt_cv(session: dict[str, Any]) -> CVData | None:
    raw = session.get("rebuilt_cv") or ""
    if not raw:
        return None
    try:
        payload = json.loads(raw)
    except (TypeError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    try:
        return CVData.model_validate(payload)
    except Exception:  # noqa: BLE001 - old or malformed sessions
        logger.warning("Could not validate rebuilt_cv for a session.")
        return None


def _session_document_or_404(session_id: int) -> dict[str, Any]:
    try:
        session = get_session_document(session_id)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Failed to load session document %s: %s", session_id, exc)
        raise HTTPException(
            status_code=500, detail="Could not load the requested session."
        ) from exc
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    structured = session.get("structured_cv")
    if isinstance(structured, dict):
        try:
            session["original_ats_output"] = render_ats_text(
                CVData.model_validate(structured)
            )
        except Exception:  # noqa: BLE001 - older sessions may be malformed
            session["original_ats_output"] = ""
    return session


@app.get("/sessions/{session_id}/pdf")
def session_pdf(session_id: int) -> StreamingResponse:
    """Download the stored PDF, regenerating it for older sessions if needed."""
    session = _session_document_or_404(session_id)
    pdf_bytes = session.get("pdf_bytes")
    if not pdf_bytes:
        cv = _load_rebuilt_cv(session)
        if cv is not None:
            try:
                pdf_bytes = render_pdf(cv)
            except Exception as exc:  # noqa: BLE001
                logger.exception("Could not regenerate PDF for %s: %s", session_id, exc)
                raise HTTPException(
                    status_code=500,
                    detail="This session has no downloadable PDF.",
                ) from exc
    if not pdf_bytes:
        raise HTTPException(
            status_code=404, detail="This session has no downloadable PDF."
        )

    headers = {
        "Content-Disposition": (
            'attachment; filename="'
            + _download_name(session.get("original_filename"), ".pdf")
            + '"'
        )
    }
    return StreamingResponse(
        io.BytesIO(bytes(pdf_bytes)),
        media_type="application/pdf",
        headers=headers,
    )


@app.get("/sessions/{session_id}/docx")
def session_docx(session_id: int) -> StreamingResponse:
    """Download the tailored CV as an editable DOCX."""
    session = _session_document_or_404(session_id)
    cv = _load_rebuilt_cv(session)
    if cv is None:
        raise HTTPException(
            status_code=404,
            detail="This session has no structured CV available for DOCX export.",
        )
    try:
        docx_bytes = render_docx(cv)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Could not generate DOCX for %s: %s", session_id, exc)
        raise HTTPException(
            status_code=500, detail="Could not generate the DOCX download."
        ) from exc

    headers = {
        "Content-Disposition": (
            'attachment; filename="'
            + _download_name(session.get("original_filename"), ".docx")
            + '"'
        )
    }
    return StreamingResponse(
        io.BytesIO(docx_bytes),
        media_type=(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
        headers=headers,
    )
