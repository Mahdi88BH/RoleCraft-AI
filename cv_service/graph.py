"""LangGraph workflow for rebuilding a CV against a job description."""

from __future__ import annotations

import io
import json
import logging
import re
from typing import Any

from langgraph.graph import END, START, StateGraph
from pypdf import PdfReader

from ats_formatter import ensure_ats_output, render_structured_cv
from db import insert_session
from llm_clients import get_gemini_llm, get_groq_llm
from state import CVData, CVState, JobAnalysis

logger = logging.getLogger(__name__)

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(\+?\d[\d\s().-]{7,}\d)")
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has",
    "have", "in", "is", "it", "its", "of", "on", "or", "that", "the", "to",
    "was", "were", "will", "with", "you", "your", "we", "our", "this", "these",
    "those", "can", "must", "should", "would", "able", "using", "work",
    "working", "role", "position", "job", "team", "teams", "experience",
}


def _message_text(response: Any) -> str:
    """Extract text from a LangChain response, including Gemini content blocks."""
    content = getattr(response, "content", response)
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                parts.append(str(item.get("text", "")))
        return "".join(parts)
    return str(content)


def _extract_json(text: str) -> Any:
    """Parse a JSON object from an LLM response, tolerating code fences."""
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end > start:
            return json.loads(cleaned[start : end + 1])
        raise


def _invoke_with_retry(llm: Any, prompt: str, *, label: str, retries: int = 1) -> Any:
    """Invoke an LLM, retrying once before surfacing a user-friendly error."""
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            return llm.invoke(prompt)
        except Exception as exc:  # noqa: BLE001 - retry any provider failure
            last_exc = exc
            logger.warning(
                "%s attempt %d/%d failed: %s",
                label,
                attempt + 1,
                retries + 1,
                exc,
            )
    raise RuntimeError(f"{label} failed after {retries + 1} attempts.") from last_exc


def _with_warning(state: CVState, message: str) -> list[str]:
    warnings = list(state.get("warnings") or [])
    warnings.append(message)
    return warnings


def extract_pdf_text(pdf_bytes: bytes) -> str:
    """Extract text from PDF bytes using pypdf."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(pages).strip()


def _partial_cv(raw_text: str) -> CVData:
    """Regex-based fallback used when both structured parsing attempts fail."""
    lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
    email_match = EMAIL_RE.search(raw_text)
    phone_match = PHONE_RE.search(raw_text)
    email = email_match.group(0) if email_match else ""
    phone = phone_match.group(0) if phone_match else ""

    name = ""
    for line in lines[:10]:
        if email and email in line:
            continue
        if phone and phone in line:
            continue
        if len(line) <= 80 and not any(character.isdigit() for character in line):
            name = line
            break

    return CVData(name=name, email=email, phone=phone)


def _fallback_job_analysis(job_description: str) -> JobAnalysis:
    """Keyword-frequency fallback when the job analysis LLM call fails."""
    counts: dict[str, int] = {}
    for word in re.findall(r"[A-Za-z][A-Za-z0-9+#./-]*", job_description):
        lowered = word.lower()
        if len(lowered) < 3 or lowered in STOPWORDS:
            continue
        counts[lowered] = counts.get(lowered, 0) + 1
    keywords = [
        word
        for word, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:15]
    ]
    return JobAnalysis(keywords=keywords)


def ingest_cv(state: CVState) -> dict[str, Any]:
    """A. Extract the raw text from the uploaded PDF."""
    try:
        pdf_bytes = state.get("pdf_bytes") or b""
        if not pdf_bytes:
            raise ValueError("No PDF data received.")
        raw_text = extract_pdf_text(pdf_bytes)
        if not raw_text.strip():
            raise ValueError(
                "No extractable text was found in the PDF. "
                "The file may be scanned or image-only."
            )
        logger.info(
            "Extracted %d characters from %s.",
            len(raw_text),
            state.get("original_filename", "uploaded.pdf"),
        )
        return {"raw_cv_text": raw_text, "status": "processing", "error": None}
    except Exception as exc:  # noqa: BLE001 - convert to state error
        logger.exception("CV ingestion failed: %s", exc)
        return {
            "error": f"Could not read the uploaded PDF: {exc}",
            "status": "failed",
        }


def parse_cv(state: CVState) -> dict[str, Any]:
    """B. Parse raw CV text into validated structured JSON using Groq."""
    raw_text = state.get("raw_cv_text", "")
    if not raw_text.strip():
        return {"error": "The extracted CV text is empty.", "status": "failed"}

    prompt = f"""You are a precise CV parser. Convert the CV text into a single
JSON object with exactly these keys:

{{
  "name": "",
  "email": "",
  "phone": "",
  "location": "",
  "summary": "",
  "work_experience": [
    {{"title": "", "company": "", "dates": "", "bullet_points": [""]}}
  ],
  "education": [
    {{"degree": "", "institution": "", "dates": "", "details": ""}}
  ],
  "skills": [""],
  "certifications": [""]
}}

Rules:
- Return ONLY valid JSON, with no commentary and no code fences.
- Preserve facts exactly as written. Do not invent experience, dates, or skills.
- Use "" for missing text and [] for missing lists.
- Keep dates in their original form.

CV TEXT:
<<<
{raw_text}
>>>
"""

    try:
        response = _invoke_with_retry(
            get_groq_llm(), prompt, label="CV parsing"
        )
        structured = CVData.model_validate(_extract_json(_message_text(response)))
        return {
            "structured_cv": structured.model_dump(),
            "status": "processing",
            "error": None,
        }
    except Exception as exc:  # noqa: BLE001 - try the simpler prompt next
        logger.warning("Primary CV parsing failed: %s", exc)

    fallback_prompt = f"""Extract this CV into a JSON object with the keys:
name, email, phone, summary, work_experience, education, skills, certifications.
Return ONLY JSON. Do not invent anything. Use [] for missing lists.

CV TEXT:
<<<
{raw_text}
>>>
"""

    try:
        response = _invoke_with_retry(
            get_groq_llm(), fallback_prompt, label="Fallback CV parsing"
        )
        structured = CVData.model_validate(_extract_json(_message_text(response)))
        return {
            "structured_cv": structured.model_dump(),
            "status": "processing",
            "warnings": _with_warning(
                state,
                "Primary CV parsing failed; a simplified extraction was used.",
            ),
            "error": None,
        }
    except Exception as exc:  # noqa: BLE001 - use partial results
        logger.exception("Fallback CV parsing failed: %s", exc)
        partial = _partial_cv(raw_text)
        return {
            "structured_cv": partial.model_dump(),
            "status": "processing",
            "warnings": _with_warning(
                state,
                "Structured CV parsing failed; only partial contact details "
                "could be recovered.",
            ),
            "error": None,
        }


def analyse_job_description(state: CVState) -> dict[str, Any]:
    """C. Extract keywords and requirements from the job description using Groq."""
    job_description = (state.get("job_description") or "").strip()
    if not job_description:
        return {"error": "The job description is empty.", "status": "failed"}

    prompt = f"""Analyse the job description below and return ONLY a JSON object
with exactly these keys:

{{
  "key_requirements": [""],
  "keywords": [""],
  "must_have_skills": [""],
  "responsibilities": [""],
  "seniority": ""
}}

Rules:
- Return ONLY valid JSON, with no commentary and no code fences.
- Keywords should be concrete technologies, tools, and role-critical terms.
- Use short phrases rather than full sentences.
- Do not invent requirements that are not present.

JOB DESCRIPTION:
<<<
{job_description}
>>>
"""

    try:
        response = _invoke_with_retry(
            get_groq_llm(), prompt, label="Job description analysis"
        )
        analysis = JobAnalysis.model_validate(
            _extract_json(_message_text(response))
        )
        return {
            "job_analysis": analysis.model_dump(),
            "status": "processing",
            "error": None,
        }
    except Exception as exc:  # noqa: BLE001 - degrade gracefully
        logger.exception("Job description analysis failed: %s", exc)
        fallback = _fallback_job_analysis(job_description)
        return {
            "job_analysis": fallback.model_dump(),
            "status": "processing",
            "warnings": _with_warning(
                state,
                "Job description analysis failed; keyword extraction was used "
                "as a fallback.",
            ),
            "error": None,
        }


def rebuild_cv(state: CVState) -> dict[str, Any]:
    """D. Rewrite and reorder the CV against the job analysis using Gemini."""
    structured_cv = state.get("structured_cv") or {}
    job_analysis = state.get("job_analysis") or {}

    prompt = f"""You are an expert resume writer. Rewrite the candidate's CV so
it is tailored to the target job while remaining completely truthful.

Requirements:
- Return ONLY a valid JSON object using the SAME schema as the original CV.
- Reorder and emphasise skills that match the job analysis.
- Rewrite the summary and bullet points to include relevant keywords naturally.
- Keep every claim grounded in the original CV. Never invent experience,
  employers, dates, education, or certifications.
- Keep dates consistent and preserve the original facts.
- Keep bullets concise and achievement-oriented.

ORIGINAL CV JSON:
{json.dumps(structured_cv, ensure_ascii=False)}

JOB ANALYSIS JSON:
{json.dumps(job_analysis, ensure_ascii=False)}
"""

    try:
        response = _invoke_with_retry(
            get_gemini_llm(), prompt, label="CV rebuild"
        )
        rebuilt = CVData.model_validate(_extract_json(_message_text(response)))
        return {
            "rebuilt_cv": json.dumps(rebuilt.model_dump(), ensure_ascii=False),
            "status": "processing",
            "error": None,
        }
    except Exception as exc:  # noqa: BLE001 - keep the original structured CV
        logger.exception("CV rebuild failed: %s", exc)
        return {
            "rebuilt_cv": json.dumps(structured_cv, ensure_ascii=False),
            "status": "processing",
            "warnings": _with_warning(
                state,
                "CV rewriting failed; the original structured CV will be used.",
            ),
            "error": None,
        }


def format_ats(state: CVState) -> dict[str, Any]:
    """E. Produce the final ATS-ready CV using Gemini plus deterministic cleanup."""
    try:
        rebuilt_dict = json.loads(state.get("rebuilt_cv") or "{}")
        cv = CVData.model_validate(rebuilt_dict)
    except Exception:  # noqa: BLE001 - fall back to the original structure
        cv = CVData.model_validate(state.get("structured_cv") or {})

    job_analysis = state.get("job_analysis") or {}
    job_description = (state.get("job_description") or "")[:6000]

    prompt = f"""You are an ATS formatting specialist. Convert the CV JSON below
into the final plain-text CV. You MUST follow every rule:

1. Use these standard section headings exactly:
   "Professional Summary", "Work Experience", "Education", "Skills",
   "Certifications". Never use creative headings.
2. Output plain text only. Do NOT use images, tables, columns, text boxes,
   headers, footers, or graphics.
3. Use one consistent date format such as "Jan 2023 – Present".
4. Include relevant keywords from the job description naturally in the summary
   and experience bullets.
5. Keep contact details in the body of the CV, never in a header or footer.
6. Keep it to one page where possible and never more than two pages.
7. Use "•" or "-" for experience bullet points.
8. Do not invent or alter any experience, employer, date, or qualification.
9. Return ONLY the finished CV text: no explanation and no code fences.

CV JSON:
{json.dumps(cv.model_dump(), ensure_ascii=False)}

JOB ANALYSIS JSON:
{json.dumps(job_analysis, ensure_ascii=False)}

JOB DESCRIPTION:
<<<
{job_description}
>>>
"""

    try:
        response = _invoke_with_retry(
            get_gemini_llm(), prompt, label="ATS formatting"
        )
        formatted = ensure_ats_output(_message_text(response), cv)
        return {
            "ats_output": formatted,
            "status": "completed",
            "error": None,
        }
    except Exception as exc:  # noqa: BLE001 - deterministic fallback
        logger.exception("ATS formatting failed: %s", exc)
        return {
            "ats_output": render_structured_cv(cv),
            "status": "completed",
            "warnings": _with_warning(
                state,
                "Gemini ATS formatting failed; a deterministic plain-text "
                "layout was generated instead.",
            ),
            "error": None,
        }


def persist_result(state: CVState) -> dict[str, Any]:
    """F. Save the session (completed or failed) to PostgreSQL."""
    error = state.get("error")
    status = state.get("status") or ("failed" if error else "completed")
    if error:
        status = "failed"

    try:
        session_id = insert_session(
            original_filename=state.get("original_filename", ""),
            raw_cv_text=state.get("raw_cv_text", ""),
            job_description=state.get("job_description", ""),
            structured_cv=state.get("structured_cv"),
            job_analysis=state.get("job_analysis"),
            rebuilt_cv=state.get("rebuilt_cv", ""),
            ats_output=state.get("ats_output", ""),
            status=status,
        )
        return {"session_id": session_id, "status": status}
    except Exception as exc:  # noqa: BLE001 - report persistence failure
        logger.exception("Failed to persist CV session: %s", exc)
        message = f"Failed to persist the CV session: {exc}"
        if error:
            message = f"{error} {message}"
        return {"session_id": None, "status": "failed", "error": message}


def _route_on_error(state: CVState) -> str:
    """Conditional edge: stop the happy path when a node reports an error."""
    return "failed" if state.get("error") else "continue"


def build_graph():
    """Build and compile the stateful LangGraph workflow."""
    workflow = StateGraph(CVState)

    workflow.add_node("ingest_cv", ingest_cv)
    workflow.add_node("parse_cv", parse_cv)
    workflow.add_node("analyse_job_description", analyse_job_description)
    workflow.add_node("rebuild_cv", rebuild_cv)
    workflow.add_node("format_ats", format_ats)
    workflow.add_node("persist_result", persist_result)

    workflow.add_edge(START, "ingest_cv")
    workflow.add_conditional_edges(
        "ingest_cv",
        _route_on_error,
        {"continue": "parse_cv", "failed": "persist_result"},
    )
    workflow.add_conditional_edges(
        "parse_cv",
        _route_on_error,
        {"continue": "analyse_job_description", "failed": "persist_result"},
    )
    workflow.add_conditional_edges(
        "analyse_job_description",
        _route_on_error,
        {"continue": "rebuild_cv", "failed": "persist_result"},
    )
    workflow.add_conditional_edges(
        "rebuild_cv",
        _route_on_error,
        {"continue": "format_ats", "failed": "persist_result"},
    )
    workflow.add_edge("format_ats", "persist_result")
    workflow.add_edge("persist_result", END)

    return workflow.compile()


compiled_graph = build_graph()
