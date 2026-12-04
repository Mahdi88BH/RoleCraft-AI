# RoleCraft-AI

## CV Rebuilder

CV Rebuilder takes an existing CV (PDF) and a target job description, extracts
the CV with `pypdf`, parses and analyses it with Groq, rebuilds it with Gemini
via a stateful LangGraph workflow, and returns an ATS-friendly plain-text CV.
Streamlit provides the UI, FastAPI exposes the workflow as a REST service, and
PostgreSQL stores every session.

### Architecture

- `streamlit_ui` (port `8501`) — upload form, job description, result preview,
  `.txt` download, and session history. It only talks to `cv_service` over HTTP.
- `cv_service` (port `8000`) — FastAPI + LangGraph. Handles PDF ingestion, LLM
  calls, ATS formatting, and persistence.
- `postgres_db` (port `5432`) — PostgreSQL 15 storing `cv_sessions`.

Workflow: `ingest_cv → parse_cv → analyse_job_description → rebuild_cv →
format_ats → persist_result`, with conditional error routing so a failed run is
still persisted with `status = 'failed'`.

### Project layout

```
.
├── docker-compose.yml
├── .env.example
├── init.sql
├── README.md
├── cv_service/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── main.py
│   ├── graph.py
│   ├── state.py
│   ├── llm_clients.py
│   ├── db.py
│   └── ats_formatter.py
└── streamlit_ui/
    ├── Dockerfile
    ├── requirements.txt
    └── app.py
```

### Prerequisites

- Docker with Compose v2 (`docker compose`)
- A Groq API key and a Google Gemini API key

### Configuration

```bash
cp .env.example .env
```

Then fill in `GROQ_API_KEY` and `GOOGLE_API_KEY` in `.env`. Docker Compose reads
that file automatically. Keys are never hard-coded.

Optional model overrides (defaults match the workflow requirements):

```bash
GROQ_MODEL=openai/gpt-oss-20b
GEMINI_MODEL=gemini-3.1-pro-preview
```

If a preview model is unavailable on your account, set `GEMINI_MODEL` (and/or
`GROQ_MODEL`) to a model you have access to.

### Run

```bash
docker compose up --build
```

- Streamlit UI: <http://localhost:8501>
- FastAPI docs: <http://localhost:8000/docs>
- Health check: <http://localhost:8000/health>

The database schema is created from `init.sql` on first start; the service also
runs `CREATE TABLE IF NOT EXISTS` on startup for resilience.

### API

| Method | Path                | Description                                        |
| ------ | ------------------- | -------------------------------------------------- |
| GET    | `/health`           | Service and database health                        |
| POST   | `/rebuild-cv`       | Multipart `cv_file` (PDF) + `job_description` form |
| GET    | `/sessions`         | Recent sessions for the sidebar                    |
| GET    | `/sessions/{id}`    | One session, including its ATS output              |

`POST /rebuild-cv` returns `session_id`, `status`, `ats_output`, and an optional
`warning`/`error` message.

### ATS output rules

The final CV uses standard headings (`Professional Summary`, `Work Experience`,
`Education`, `Skills`, `Certifications`), plain text/simple markdown, consistent
dates such as `Jan 2023 – Present`, in-body contact details, and `•` bullets.
Images, tables, columns, text boxes, and header/footer content are removed.

### Troubleshooting

- **`cv_service` exits at startup** — confirm PostgreSQL is healthy and the keys
  are present in `.env`; check `docker compose logs cv_service`.
- **LLM 4xx errors** — verify the selected model names are available for your
  keys, or override `GROQ_MODEL` / `GEMINI_MODEL`.
- **Empty/partial extraction** — scanned PDFs without a text layer are not
  supported by `pypdf`; upload a text-based PDF.

### Security

Keep `.env` out of version control. In production, inject keys as platform
environment variables or Docker secrets rather than baking them into images.