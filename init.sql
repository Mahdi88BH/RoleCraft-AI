-- Initial schema for the CV Rebuilder application.
-- Mounted into the PostgreSQL container at /docker-entrypoint-initdb.d/init.sql.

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

CREATE INDEX IF NOT EXISTS idx_cv_sessions_created_at
    ON cv_sessions (created_at DESC);
