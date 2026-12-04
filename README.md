# RoleCraft-AI

## CV Rebuilder

CV Rebuilder turns an existing CV PDF and a target job description into a
truthful, visibly tailored CV. The backend parses the CV, analyses the job,
maps supported evidence, rewrites sections, verifies truthfulness, and renders
a selectable PDF plus an editable DOCX. Streamlit is the UI, FastAPI exposes the
workflow, and PostgreSQL stores each session.

### Architecture

- `streamlit_ui` (port `8501`) — upload form, optional output language, result
  preview, before/after diff, warnings, session history, and downloads. It only
  talks to `cv_service` over HTTP.
- `cv_service` (port `8000`) — FastAPI + LangGraph. Handles PDF ingestion,
  Groq LLM calls, gap analysis, rewriting, verification, deterministic
  rendering, and persistence.
- `postgres_db` (port `5432`) — PostgreSQL 15 storing `cv_sessions`, including
  match scores, change summaries, warnings, and the generated PDF bytes.

Workflow:

```text
ingest_cv -> parse_cv -> analyse_job -> gap_analysis -> rewrite_sections
          -> verify -> (rewrite_sections again if needed) -> render
          -> persist_result
```

If a run fails, it is still persisted with `status = 'failed'`.

### Project layout

```text
.
├── docker-compose.yml
├── .env.example
├── init.sql
├── README.md
├── VERIFY_ON_HOST.md
├── cv_service/
│   ├── Dockerfile
│   ├── .dockerignore
│   ├── requirements.txt
│   ├── pytest.ini
│   ├── main.py
│   ├── graph.py
│   ├── state.py
│   ├── llm_clients.py
│   ├── extraction.py
│   ├── gap_analysis.py
│   ├── verification.py
│   ├── renderer.py
│   ├── ats_formatter.py
│   ├── db.py
│   ├── assets/DejaVuSans.ttf
│   ├── assets/DejaVuSans-Bold.ttf
│   └── tests/
└── streamlit_ui/
    ├── Dockerfile
    ├── .dockerignore
    ├── requirements.txt
    └── app.py
```

### Prerequisites

- Docker with Compose v2 (`docker compose`)
- A Groq API key

### Configuration

```bash
cp .env.example .env
```

Then fill in `GROQ_API_KEY` in `.env`. Docker Compose reads that file
automatically. Keys are never hard-coded.

Key variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `GROQ_API_KEY` | required | Groq authentication |
| `GROQ_MODEL_EXTRACT` | `openai/gpt-oss-20b` | Parsing and job analysis |
| `GROQ_MODEL_REWRITE` | `openai/gpt-oss-120b` | Section rewriting |
| `GROQ_TIMEOUT` | `60` | Per-request Groq timeout (seconds) |
| `OCR_LANGS` | `eng+fra` | Tesseract languages for scanned PDFs |
| `LOG_LEVEL` | `INFO` | Service log level |
| `MAX_REWRITE_LOOPS` | `2` | Maximum rewrite passes |
| `CV_REQUEST_TIMEOUT` | `600` | Streamlit request timeout (seconds) |
| `DB_INIT_RETRIES` | `15` | Database startup retry count |
| `DB_INIT_DELAY` | `2` | Seconds between database retries |

Docker Compose supplies `DATABASE_URL` and `CV_SERVICE_URL`. You can override
`DATABASE_URL` for local development.

### Run

```bash
docker compose up --build
```

- Streamlit UI: <http://localhost:8501>
- FastAPI docs: <http://localhost:8000/docs>
- Health check: <http://localhost:8000/health>

The database schema is created from `init.sql` on first start. The service also
runs idempotent `CREATE TABLE`/`ALTER TABLE ADD COLUMN IF NOT EXISTS` migrations
on startup, so existing Docker volumes are upgraded without deleting sessions.

### API

| Method | Path | Description |
| --- | --- | --- |
| GET | `/health` | Service and database health |
| POST | `/rebuild-cv` | Multipart `cv_file` (PDF), `job_description`, optional `output_language` |
| GET | `/sessions` | Recent sessions for the sidebar |
| GET | `/sessions/{id}` | One session, including ATS output and scores |
| GET | `/sessions/{id}/pdf` | Download the generated PDF |
| GET | `/sessions/{id}/docx` | Download the generated DOCX |

`POST /rebuild-cv` returns:

- `session_id`, `status`, `ats_output`, `original_ats_output`
- `match_score_before`, `match_score_after`
- `changes_summary`, `keywords_added`, `keywords_missing_unsupported`
- `warnings`, `warning`, `error`

Statuses are `completed`, `completed_with_warnings`, or `failed`.

### Truthfulness and rendering

- Parsing uses structured output with schema validation and retries.
- Gap analysis uses explicit aliases (`JS`/`JavaScript`, `Postgres`/`PostgreSQL`)
  and evidence snippets. Missing skills are never claimed without evidence.
- Rewriting keeps employers, titles, dates, degrees, institutions,
  certifications, and existing metrics unchanged.
- Verification rejects invented companies, titles, dates, degrees,
  institutions, certifications, skills, and numbers. It also checks that at
  least 40% of bullets changed and that keyword coverage improved.
- If verification still fails after the loop limit, the best version is returned
  with `completed_with_warnings` and explicit warnings.
- Rendering is deterministic: one column, standard headings, real bullets, no
  tables/images/columns, Unicode DejaVu fonts, target 1 page and maximum 2.
- Every PDF is re-opened and checked for extractable text, the candidate name,
  all section headings, and at least 90% of bullets before it is returned.

### Tests

From `cv_service`:

```bash
python -m pytest
```

The suite covers extraction (single-column, two-column, accented/non-Latin),
gap analysis and aliases, truthfulness/change gates, Unicode PDF round-trip,
DOCX validity, and the full graph with fake LLMs. Live Groq tests are skipped
unless both `GROQ_API_KEY` and `RUN_GROQ_INTEGRATION=1` are set.

### Troubleshooting

- **`cv_service` exits at startup** — confirm PostgreSQL is healthy and the keys
  are present in `.env`; check `docker compose logs cv_service`.
- **Health is degraded** — `/health` reports `database: false` when PostgreSQL
  is unreachable. The API stays up so the error is visible.
- **LLM 4xx errors** — verify the selected model names are available for your
  account, or override `GROQ_MODEL_EXTRACT` / `GROQ_MODEL_REWRITE`.
- **Scanned PDFs** — OCR needs Tesseract and its language packs in the image. If
  OCR still fails, the API returns a clear scanned-PDF error instead of an empty
  CV.

### Security

Keep `.env` out of version control. In production, inject keys as platform
environment variables or Docker secrets rather than baking them into images.
Do not log API keys or full CV contents.
