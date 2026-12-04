# Verify on the host

These checks require Docker and a real Groq key. They were not run in the
development container (no Docker daemon). Run them from the repository root.

## 1. Configure

```bash
cp .env.example .env
# Edit .env and set GROQ_API_KEY. Keep the default model names unless your
# Groq account requires different ones.
```

## 2. Clean build and startup

```bash
docker compose build --no-cache
docker compose up -d
docker compose ps
```

Expected: `postgres_db`, `cv_service`, and `streamlit_ui` are running.
`cv_service` becomes `healthy` after its start period.

```bash
curl -s http://localhost:8000/health
```

Expected: HTTP 200 with `"status":"ok"` and `"database":true`.

```bash
docker compose logs --tail=150 cv_service
docker compose logs --tail=100 streamlit_ui
```

Expected: no traceback and no database authentication errors.

## 3. Image dependencies

```bash
docker compose exec cv_service tesseract --version
docker compose exec cv_service tesseract --list-langs
```

Expected: Tesseract is installed and `eng`, `fra`, and `ara` are listed.

```bash
docker compose exec cv_service python -c "from renderer import _register_fonts; from reportlab.pdfbase import pdfmetrics; _register_fonts(); print(pdfmetrics.getFont('CVDejaVu').fontName)"
docker compose exec cv_service ls -l /usr/share/fonts/truetype/dejavu /app/assets
```

Expected: the DejaVu font registers and the bundled font assets are present.

## 4. Existing-volume migration

Create at least one session in the UI first, then restart without deleting the
volume:

```bash
docker compose down
docker compose up --build -d
docker compose exec postgres_db psql -U cvuser -d cvdb -c "\d cv_sessions"
docker compose exec postgres_db psql -U cvuser -d cvdb -c "SELECT count(*) FROM cv_sessions;"
```

Expected: the new columns exist (`match_score_before`, `match_score_after`,
`changes_summary`, `warnings`, `pdf_bytes`) and the session count is unchanged.
Do not use `docker compose down -v` for this check; that deletes the volume.

Optional clean-volume check (destructive):

```bash
docker compose down -v
docker compose up --build -d
```

Expected: startup succeeds with a fresh database.

## 5. Degraded health behavior

```bash
docker compose stop postgres_db
curl -s -o /tmp/health.json -w "%{http_code}\n" http://localhost:8000/health
cat /tmp/health.json
```

Expected: HTTP 200 with `"status":"degraded"` and `"database":false` (the API
stays up so the failure is visible).

Wait for the container health interval (about 30-60 seconds), then:

```bash
docker inspect --format '{{.State.Health.Status}}' "$(docker compose ps -q cv_service)"
```

Expected: `unhealthy`.

Restore the database:

```bash
docker compose start postgres_db
docker compose ps
curl -s http://localhost:8000/health
```

Expected: database health returns and `cv_service` becomes healthy again.

## 6. Real CV through the API

Use a real text-based CV PDF and a real job description. With `jq` installed:

```bash
curl -s -X POST http://localhost:8000/rebuild-cv \
  -F "cv_file=@/absolute/path/to/cv.pdf;type=application/pdf" \
  -F "job_description=< /absolute/path/to/job.txt" \
  -F "output_language=" \
  -o /tmp/rebuild.json

python3 -m json.tool /tmp/rebuild.json
```

Expected:

- `status` is `completed` or `completed_with_warnings`.
- `ats_output` contains the candidate name and standard headings.
- `match_score_after` is present.
- `warnings` and `changes_summary` are present.
- If `status` is `completed_with_warnings`, read the warnings: they should be
  specific and honest, not generic success text.

Download both files:

```bash
SESSION_ID=$(python3 -c "import json; print(json.load(open('/tmp/rebuild.json'))['session_id'])")
curl -s -o /tmp/tailored.pdf "http://localhost:8000/sessions/${SESSION_ID}/pdf"
curl -s -o /tmp/tailored.docx "http://localhost:8000/sessions/${SESSION_ID}/docx"
file /tmp/tailored.pdf /tmp/tailored.docx
```

Expected: a PDF and a DOCX. Open the PDF and confirm:

- The text is selectable.
- The CV is visually tailored to the role.
- It is one page, or at most two.
- Headings and bullets are present.
- There is no empty `Not provided.` section.
- Names, employers, titles, dates, degrees, and certifications match the
  original CV.

Open the DOCX and confirm it is editable and contains the same content.

## 7. Real CV through the UI

Open <http://localhost:8501>, upload the same CV and job description, and
rebuild. Confirm:

- The progress/status panel appears.
- Before/after match scores are visible.
- The before/after text and unified diff are visible.
- Keywords emphasised and honest gaps are visible.
- PDF, DOCX, and text downloads work.
- A `completed_with_warnings` result is visually distinct.
- The session appears in the sidebar history and reopens correctly.

## 8. Scanned PDF behavior

Upload a scanned/image-only PDF. Expected: either OCR succeeds or the request
fails with a clear scanned-PDF/OCR error. It must not return an empty or
looks-empty CV as `completed`.

## 9. Local test suite

```bash
cd cv_service
python -m pytest
```

Expected: all tests pass. Live Groq tests are skipped unless
`RUN_GROQ_INTEGRATION=1` is also set.

## 10. Shutdown

```bash
docker compose down
```
