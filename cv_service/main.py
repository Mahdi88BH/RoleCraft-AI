"""FastAPI entry point for the CV Rebuilder service."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import Any

from dotenv import load_dotenv

load_dotenv()

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from db import get_session, init_db, list_sessions, ping_db
from graph import compiled_graph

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
    warning: str | None = None
    error: str | None = None


class SessionSummary(BaseModel):
    id: int
    created_at: str | None = None
    original_filename: str | None = None
    status: str | None = None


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
    description="LangGraph workflow that rebuilds a CV into an ATS-ready format.",
    version="1.0.0",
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
) -> RebuildResponse:
    """Run the LangGraph workflow over an uploaded PDF and job description."""
    filename = cv_file.filename or "uploaded_cv.pdf"

    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400, detail="Only PDF files are accepted."
        )

    content_type = (cv_file.content_type or "").lower()
    if content_type and content_type not in (
        "application/pdf",
        "application/octet-stream",
    ):
        raise HTTPException(
            status_code=400, detail="Only PDF files are accepted."
        )

    description = (job_description or "").strip()
    if not description:
        raise HTTPException(
            status_code=400, detail="The job description must not be empty."
        )

    pdf_bytes = await cv_file.read()
    if not pdf_bytes:
        raise HTTPException(
            status_code=400, detail="The uploaded PDF is empty."
        )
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
            detail="The CV rebuild workflow failed unexpectedly. "
            "Please try again.",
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
        warning=warning,
        error=error,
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
    return session
