"""PostgreSQL helpers for persisting and reading CV sessions."""

from __future__ import annotations

import logging
import os
import time
from datetime import datetime
from typing import Any

import psycopg2
from dotenv import load_dotenv
from psycopg2.extras import Json, RealDictCursor

load_dotenv()

logger = logging.getLogger(__name__)

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://cvuser:cvpassword@postgres_db:5432/cvdb",
)

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS cv_sessions (
    id                  SERIAL PRIMARY KEY,
    created_at          TIMESTAMP DEFAULT NOW(),
    original_filename   TEXT,
    raw_cv_text         TEXT,
    job_description     TEXT,
    structured_cv       JSONB,
    job_analysis        JSONB,
    rebuilt_cv          TEXT,
    ats_output          TEXT,
    status              TEXT,
    match_score_before  INTEGER,
    match_score_after   INTEGER,
    changes_summary     JSONB,
    warnings            JSONB,
    pdf_bytes           BYTEA
);
"""

MIGRATION_SQL = """
ALTER TABLE cv_sessions
    ADD COLUMN IF NOT EXISTS match_score_before INTEGER,
    ADD COLUMN IF NOT EXISTS match_score_after INTEGER,
    ADD COLUMN IF NOT EXISTS changes_summary JSONB,
    ADD COLUMN IF NOT EXISTS warnings JSONB,
    ADD COLUMN IF NOT EXISTS pdf_bytes BYTEA;
"""

CREATE_INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_cv_sessions_created_at
    ON cv_sessions (created_at DESC);
"""

SESSION_COLUMNS = """
    id,
    created_at,
    original_filename,
    raw_cv_text,
    job_description,
    structured_cv,
    job_analysis,
    rebuilt_cv,
    ats_output,
    status,
    match_score_before,
    match_score_after,
    changes_summary,
    warnings
"""


def get_connection() -> psycopg2.extensions.connection:
    """Open a new PostgreSQL connection."""
    return psycopg2.connect(DATABASE_URL, connect_timeout=5)


def _init_retries() -> tuple[int, float]:
    try:
        retries = max(1, int(os.getenv("DB_INIT_RETRIES", "15")))
    except ValueError:
        retries = 15
    try:
        delay = max(0.0, float(os.getenv("DB_INIT_DELAY", "2.0")))
    except ValueError:
        delay = 2.0
    return retries, delay


def init_db(retries: int | None = None, delay: float | None = None) -> None:
    """Create the schema and migrate existing volumes, retrying on startup."""
    env_retries, env_delay = _init_retries()
    attempts = env_retries if retries is None else retries
    pause = env_delay if delay is None else delay
    last_exc: Exception | None = None

    for attempt in range(1, attempts + 1):
        try:
            conn = get_connection()
            try:
                with conn:
                    with conn.cursor() as cursor:
                        cursor.execute(CREATE_TABLE_SQL)
                        cursor.execute(MIGRATION_SQL)
                        cursor.execute(CREATE_INDEX_SQL)
                logger.info("Database schema is ready.")
                return
            finally:
                conn.close()
        except psycopg2.Error as exc:
            last_exc = exc
            logger.warning(
                "Database not ready (attempt %d/%d): %s",
                attempt,
                attempts,
                exc,
            )
            if attempt < attempts:
                time.sleep(pause)
    raise RuntimeError(
        f"Could not initialise the database after {attempts} attempts."
    ) from last_exc


def ping_db() -> bool:
    """Return True when PostgreSQL is reachable."""
    try:
        conn = get_connection()
        try:
            with conn.cursor() as cursor:
                cursor.execute("SELECT 1;")
                cursor.fetchone()
        finally:
            conn.close()
        return True
    except Exception as exc:  # noqa: BLE001 - health check must never raise
        logger.warning("Database health check failed: %s", exc)
        return False


def insert_session(
    *,
    original_filename: str,
    raw_cv_text: str,
    job_description: str,
    structured_cv: dict[str, Any] | None,
    job_analysis: dict[str, Any] | None,
    rebuilt_cv: str,
    ats_output: str,
    status: str,
    match_score_before: int | None = None,
    match_score_after: int | None = None,
    changes_summary: list[str] | None = None,
    warnings: list[str] | None = None,
    pdf_bytes: bytes | None = None,
) -> int:
    """Insert a completed or failed session and return its ID."""
    sql = """
        INSERT INTO cv_sessions (
            original_filename,
            raw_cv_text,
            job_description,
            structured_cv,
            job_analysis,
            rebuilt_cv,
            ats_output,
            status,
            match_score_before,
            match_score_after,
            changes_summary,
            warnings,
            pdf_bytes
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING id;
    """
    values = (
        original_filename,
        raw_cv_text,
        job_description,
        Json(structured_cv) if structured_cv is not None else None,
        Json(job_analysis) if job_analysis is not None else None,
        rebuilt_cv,
        ats_output,
        status,
        match_score_before,
        match_score_after,
        Json(changes_summary or []),
        Json(warnings or []),
        pdf_bytes,
    )

    conn = get_connection()
    try:
        with conn:
            with conn.cursor() as cursor:
                cursor.execute(sql, values)
                row = cursor.fetchone()
        if row is None:
            raise RuntimeError("Insert did not return a session ID.")
        session_id = int(row[0])
        logger.info("Persisted CV session %s with status %s.", session_id, status)
        return session_id
    finally:
        conn.close()


def _serialise_row(row: dict[str, Any]) -> dict[str, Any]:
    serialised: dict[str, Any] = {}
    for key, value in row.items():
        if isinstance(value, datetime):
            serialised[key] = value.isoformat()
        else:
            serialised[key] = value
    return serialised


def list_sessions(limit: int = 20) -> list[dict[str, Any]]:
    """Return recent sessions for the Streamlit sidebar."""
    sql = """
        SELECT id, created_at, original_filename, status,
               match_score_before, match_score_after
        FROM cv_sessions
        ORDER BY created_at DESC, id DESC
        LIMIT %s;
    """
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(sql, (limit,))
            rows = cursor.fetchall()
        return [_serialise_row(dict(row)) for row in rows]
    finally:
        conn.close()


def get_session(session_id: int) -> dict[str, Any] | None:
    """Return one session, excluding the binary PDF blob."""
    sql = f"SELECT {SESSION_COLUMNS} FROM cv_sessions WHERE id = %s;"
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(sql, (session_id,))
            row = cursor.fetchone()
        return _serialise_row(dict(row)) if row else None
    finally:
        conn.close()


def get_session_document(session_id: int) -> dict[str, Any] | None:
    """Return the raw PDF/document fields for download endpoints."""
    sql = """
        SELECT original_filename, ats_output, rebuilt_cv, pdf_bytes
        FROM cv_sessions
        WHERE id = %s;
    """
    conn = get_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cursor:
            cursor.execute(sql, (session_id,))
            row = cursor.fetchone()
        if not row:
            return None
        data = dict(row)
        if data.get("pdf_bytes") is not None:
            data["pdf_bytes"] = bytes(data["pdf_bytes"])
        return data
    finally:
        conn.close()
