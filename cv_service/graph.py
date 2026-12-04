"""LangGraph workflow for truthful, job-targeted CV rebuilding."""

from __future__ import annotations

import json
import logging
import os
import re
from collections import Counter
from functools import wraps
from typing import Any, Callable

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from db import insert_session
from extraction import extract_cv_text
from gap_analysis import ALIASES, build_match_plan, dedupe_terms
from llm_clients import get_groq_llm, structured_output
from renderer import render_ats_text, render_docx, render_pdf
from state import (
    BulletsRewrite,
    CVData,
    CVState,
    JobAnalysis,
    SkillsRewrite,
    SummaryRewrite,
)
from verification import verify_rewrite

logger = logging.getLogger(__name__)

PROTECTED_RULES = """
Hard truthfulness rules:
- Never invent employers, job titles, dates, degrees, institutions, certifications,
  skills, tools, projects, responsibilities, or metrics.
- Preserve every employer, title, date, degree, institution and certification exactly.
- You may reorder and rewrite existing evidence, but do not add facts.
- Keep the CV in its original language unless the user explicitly asks for another.
- Do not silently drop jobs, education, projects, certifications or languages.
- Return only the requested JSON structure.
""".strip()

REWRITE_SYSTEM = f"""
You are a meticulous CV editor and ATS specialist. You tailor existing evidence
to a target job without exaggerating. {PROTECTED_RULES}
""".strip()

_FALLBACK_STOPWORDS = {
    "and",
    "are",
    "but",
    "for",
    "from",
    "have",
    "into",
    "our",
    "that",
    "the",
    "their",
    "this",
    "with",
    "you",
    "your",
    "will",
    "work",
    "working",
    "role",
    "team",
    "teams",
    "experience",
    "skills",
    "ability",
    "including",
    "required",
    "requirements",
    "responsibilities",
    "preferred",
    "plus",
    "years",
    "year",
    "strong",
    "good",
    "excellent",
    "knowledge",
    "using",
    "use",
    "new",
    "well",
    "across",
    "within",
    "also",
    "more",
    "most",
    "other",
    "all",
    "any",
    "can",
    "may",
}

_LLM_OVERRIDE: dict[str, Any] = {}


def set_llm_override(model_type: str, llm: Any) -> None:
    """Inject a fake LLM in tests."""
    _LLM_OVERRIDE[model_type] = llm


def clear_llm_override() -> None:
    _LLM_OVERRIDE.clear()


def _get_llm(model_type: str) -> Any:
    return _LLM_OVERRIDE.get(model_type) or get_groq_llm(model_type)


def _messages(system: str, human: str) -> list[tuple[str, str]]:
    return [("system", system), ("human", human)]


def _warnings(state: CVState, *new: str) -> list[str]:
    values = list(state.get("warnings") or [])
    for item in new:
        if item and item not in values:
            values.append(item)
    return values


def _max_rewrite_loops() -> int:
    raw = os.getenv("MAX_REWRITE_LOOPS", "2").strip()
    try:
        return max(1, int(raw))
    except ValueError:
        return 2


def _guarded(node: Callable[[CVState], dict[str, Any]]) -> Callable[[CVState], dict[str, Any]]:
    """Turn unexpected node failures into a failed workflow state."""

    @wraps(node)
    def wrapper(state: CVState) -> dict[str, Any]:
        if state.get("error"):
            return {}
        try:
            return node(state)
        except Exception as exc:  # noqa: BLE001 - reported through state
            logger.exception("Workflow node %s failed.", node.__name__)
            message = str(exc).strip() or f"{node.__name__} failed."
            return {"error": message, "status": "failed"}

    return wrapper


def _cv_from_state(state: CVState) -> CVData:
    try:
        return CVData.model_validate(state.get("structured_cv") or {})
    except ValidationError as exc:
        raise ValueError(f"The structured CV is invalid: {exc}") from exc


def _job_from_state(state: CVState) -> JobAnalysis:
    try:
        return JobAnalysis.model_validate(state.get("job_analysis") or {})
    except ValidationError as exc:
        raise ValueError(f"The job analysis is invalid: {exc}") from exc


def _cv_quality_issues(cv: CVData) -> list[str]:
    issues: list[str] = []
    if not cv.name.strip():
        issues.append("the candidate's name is missing")
    has_experience_bullets = any(
        job.bullet_points for job in cv.work_experience
    )
    if not has_experience_bullets and not cv.education:
        issues.append(
            "no work-experience bullets and no education entries were extracted"
        )
    return issues


def _mentions(text: str, alias: str) -> bool:
    pattern = rf"(?<!\w){re.escape(alias)}(?!\w)"
    return bool(re.search(pattern, text, flags=re.IGNORECASE))


def _fallback_job_analysis(job_description: str) -> JobAnalysis:
    """Build a useful analysis when the job-analysis LLM call fails."""
    lines = [line.strip(" \t-•") for line in job_description.splitlines() if line.strip()]
    known: list[str] = []
    for canonical, aliases in ALIASES.items():
        if any(_mentions(job_description, alias) for alias in (canonical, *aliases)):
            known.append(canonical)

    words = re.findall(r"[A-Za-z][A-Za-z0-9+#./'-]{2,}", job_description)
    counts = Counter(
        word.casefold()
        for word in words
        if word.casefold() not in _FALLBACK_STOPWORDS
    )
    frequent = [word for word, _ in counts.most_common(20)]
    keywords = dedupe_terms([*known, *frequent])

    lower = job_description.casefold()
    seniority = ""
    for label in ("principal", "staff", "lead", "head", "director", "senior",
                  "junior", "mid-level", "manager", "intern"):
        if label in lower:
            seniority = label
            break

    title = lines[0][:120] if lines else ""
    requirement_lines = [line for line in lines[1:12] if len(line.split()) <= 30]
    return JobAnalysis(
        key_requirements=requirement_lines[:10],
        keywords=keywords[:30],
        must_have_skills=known[:15],
        nice_to_have=[],
        responsibilities=requirement_lines[:10],
        seniority=seniority,
        job_title=title,
        industry="",
    )


@_guarded
def ingest_cv(state: CVState) -> dict[str, Any]:
    text, method = extract_cv_text(state.get("pdf_bytes") or b"")
    if not text.strip():
        raise ValueError(
            "No readable text was found in the PDF. Try a text-based PDF or a "
            "clearer scan."
        )
    warnings = _warnings(state)
    if method == "ocr":
        warnings.append(
            "The CV was read with OCR; please check names, dates and numbers."
        )
    return {
        "raw_cv_text": text,
        "extraction_method": method,
        "warnings": warnings,
        "status": "processing",
    }


@_guarded
def parse_cv(state: CVState) -> dict[str, Any]:
    llm = _get_llm("extract")
    raw_text = state.get("raw_cv_text") or ""
    messages = _messages(
        "You extract CVs into the provided structured schema. Copy facts exactly; "
        "never invent or embellish. Keep all jobs, education, projects, languages, "
        "certifications and links. Preserve the original spelling of names, "
        "employers, titles, dates and institutions.",
        "Extract this CV into the schema.\n\nCV TEXT:\n" + raw_text,
    )

    last_problem = "the output did not match the required schema"
    for attempt in range(3):
        try:
            cv = structured_output(llm, CVData, messages, label="CV parsing")
            problems = _cv_quality_issues(cv)
            if not problems:
                return {"structured_cv": cv.model_dump()}
            last_problem = "; ".join(problems)
        except Exception as exc:  # noqa: BLE001 - retry with feedback
            last_problem = str(exc)
            logger.warning("CV parsing attempt %d failed: %s", attempt + 1, exc)
        if attempt < 2:
            messages.append(
                (
                    "human",
                    "Your previous answer failed validation: "
                    f"{last_problem}. Return corrected JSON for the same CV. "
                    "Do not invent missing data.",
                )
            )

    raise ValueError(
        "The CV could not be parsed reliably: "
        f"{last_problem}. Please upload a clearer text-based CV PDF."
    )


@_guarded
def analyse_job(state: CVState) -> dict[str, Any]:
    description = state.get("job_description") or ""
    llm = _get_llm("extract")
    messages = _messages(
        "You analyse job descriptions for CV tailoring. Return only facts present "
        "in the description. Separate must-have requirements from nice-to-have "
        "requirements. Keep keywords short and specific.",
        "Analyse this job description into the schema.\n\nJOB DESCRIPTION:\n"
        + description,
    )
    warnings = _warnings(state)
    try:
        job = structured_output(llm, JobAnalysis, messages, label="Job analysis")
        if not (
            job.key_requirements
            or job.keywords
            or job.must_have_skills
            or job.nice_to_have
        ):
            raise ValueError("the analysis returned no requirements or keywords")
        return {"job_analysis": job.model_dump(), "warnings": warnings}
    except Exception as exc:  # noqa: BLE001 - deterministic fallback
        logger.warning("Job analysis failed; using fallback: %s", exc)
        job = _fallback_job_analysis(description)
        warnings.append(
            "The job-analysis LLM call failed; a deterministic keyword fallback "
            "was used."
        )
        return {"job_analysis": job.model_dump(), "warnings": warnings}


@_guarded
def gap_analysis_node(state: CVState) -> dict[str, Any]:
    cv = _cv_from_state(state)
    job = _job_from_state(state)
    plan = build_match_plan(cv, job)
    return {
        "match_plan": plan.model_dump(),
        "match_score_before": plan.match_score_before,
        "keywords_missing_unsupported": plan.unsupported_keywords,
    }


def _context(state: CVState) -> str:
    cv = _cv_from_state(state)
    job = _job_from_state(state)
    plan = state.get("match_plan") or {}
    return (
        "ORIGINAL CV (source of truth):\n"
        + json.dumps(cv.model_dump(), ensure_ascii=False, indent=2)
        + "\n\nRAW CV TEXT (source of truth):\n"
        + (state.get("raw_cv_text") or "")[:12000]
        + "\n\nJOB ANALYSIS:\n"
        + json.dumps(job.model_dump(), ensure_ascii=False, indent=2)
        + "\n\nMATCH PLAN:\n"
        + json.dumps(plan, ensure_ascii=False, indent=2)
        + "\n\nREQUESTED OUTPUT LANGUAGE:\n"
        + (state.get("output_language") or "Keep the CV's original language.")
        + "\n\nPREVIOUS VERIFICATION FEEDBACK:\n"
        + (
            "\n".join(state.get("rewrite_feedback") or [])
            or "None. This is the first rewrite pass."
        )
    )


def _rewrite_summary(
    state: CVState, cv: CVData
) -> tuple[str, list[str]]:
    warnings: list[str] = []
    if not cv.summary.strip() and not cv.work_experience and not cv.education:
        return cv.summary, warnings

    messages = _messages(
        REWRITE_SYSTEM,
        _context(state)
        + "\n\nTASK: Rewrite the professional summary in 3-4 lines for this job. "
        "Use only evidence from the CV. If the CV has no summary, write a truthful "
        "one from existing experience. Return JSON with a 'summary' field.",
    )
    try:
        result = structured_output(
            _get_llm("rewrite"), SummaryRewrite, messages, label="Summary rewrite"
        )
        summary = result.summary.strip()
        return (summary or cv.summary), warnings
    except Exception as exc:  # noqa: BLE001 - keep original section
        logger.warning("Summary rewrite failed; keeping original: %s", exc)
        warnings.append("The summary could not be rewritten; the original was kept.")
        return cv.summary, warnings


def _rewrite_bullets(
    state: CVState, cv: CVData, cv_payload: dict[str, Any]
) -> list[str]:
    warnings: list[str] = []
    jobs = cv_payload.get("work_experience") or []
    for index, job_data in enumerate(jobs):
        original = cv.work_experience[index]
        if not original.bullet_points:
            continue
        messages = _messages(
            REWRITE_SYSTEM,
            _context(state)
            + "\n\nTASK: Rewrite ONLY the bullet points for this job. Keep the same "
            "employer, title and dates. Reorder the most relevant evidence first. "
            "Preserve the number of bullets unless merging duplicates is "
            "unavoidable. Do not invent metrics or tools. Return JSON with a "
            "'bullet_points' array.\n\nJOB:\n"
            + json.dumps(job_data, ensure_ascii=False, indent=2),
        )
        try:
            result = structured_output(
                _get_llm("rewrite"),
                BulletsRewrite,
                messages,
                label=f"Bullet rewrite ({index + 1})",
            )
            bullets = [bullet for bullet in result.bullet_points if bullet.strip()]
            if bullets:
                jobs[index]["bullet_points"] = bullets
        except Exception as exc:  # noqa: BLE001 - keep original section
            logger.warning("Bullet rewrite for job %d failed: %s", index + 1, exc)
            warnings.append(
                f"The bullets for job {index + 1} could not be rewritten; the "
                "original bullets were kept."
            )
    return warnings


def _rewrite_skills(
    state: CVState, cv: CVData, cv_payload: dict[str, Any]
) -> list[str]:
    warnings: list[str] = []
    if not cv.skills:
        return warnings
    messages = _messages(
        REWRITE_SYSTEM,
        _context(state)
        + "\n\nTASK: Reorder and lightly group the existing skills for this job. "
        "You may add a keyword only when it names a skill already evidenced in the "
        "original CV or listed in the supported keywords. Keep all original skills "
        "unless a duplicate. Return JSON with a 'skills' array.\n\nORIGINAL "
        "SKILLS:\n"
        + json.dumps(cv.skills, ensure_ascii=False),
    )
    try:
        result = structured_output(
            _get_llm("rewrite"), SkillsRewrite, messages, label="Skills rewrite"
        )
        skills = [skill for skill in result.skills if skill.strip()]
        if skills:
            cv_payload["skills"] = skills
    except Exception as exc:  # noqa: BLE001 - keep original section
        logger.warning("Skills rewrite failed; keeping original: %s", exc)
        warnings.append("The skills section could not be rewritten; the original was kept.")
    return warnings


@_guarded
def rewrite_sections(state: CVState) -> dict[str, Any]:
    cv = _cv_from_state(state)
    payload = cv.model_dump()
    warnings = _warnings(state)

    summary, summary_warnings = _rewrite_summary(state, cv)
    payload["summary"] = summary
    warnings = _warnings({"warnings": warnings}, *summary_warnings)

    warnings = _warnings(
        {"warnings": warnings},
        *_rewrite_bullets(state, cv, payload),
        *_rewrite_skills(state, cv, payload),
    )

    rebuilt = CVData.model_validate(payload)
    return {
        "rebuilt_cv": rebuilt.model_dump(),
        "rewrite_loop": int(state.get("rewrite_loop") or 0) + 1,
        "warnings": warnings,
        "status": "rewriting",
    }


def _changes_summary(
    original: CVData,
    final: CVData,
    *,
    change_fraction: float,
    keywords_added: list[str],
    unsupported: list[str],
    truthfulness_ok: bool,
) -> list[str]:
    changes: list[str] = []
    if original.summary.strip() and original.summary.strip() != final.summary.strip():
        changes.append("Rewrote the professional summary for the target role.")
    elif not original.summary.strip() and final.summary.strip():
        changes.append("Added a truthful professional summary based on existing evidence.")
    if change_fraction > 0:
        changes.append(
            f"Materially rewrote {round(change_fraction * 100)}% of experience "
            "bullets to foreground relevant evidence."
        )
    if keywords_added:
        changes.append(
            "Emphasised supported keywords: " + ", ".join(keywords_added[:12])
        )
    if unsupported:
        changes.append(
            "Did not claim unsupported requirements: "
            + ", ".join(unsupported[:12])
        )
    if truthfulness_ok:
        changes.append(
            "Preserved employers, job titles, dates, education and certifications."
        )
    return changes


@_guarded
def verify(state: CVState) -> dict[str, Any]:
    original = _cv_from_state(state)
    try:
        rebuilt = CVData.model_validate(state.get("rebuilt_cv") or {})
    except ValidationError as exc:
        raise ValueError(f"The rebuilt CV is invalid: {exc}") from exc
    job = _job_from_state(state)
    before = int(state.get("match_score_before") or 0)
    loop = int(state.get("rewrite_loop") or 1)
    max_loops = _max_rewrite_loops()

    result = verify_rewrite(
        original,
        rebuilt,
        job,
        match_score_before=before,
        original_raw_text=state.get("raw_cv_text") or "",
    )

    rank = (
        result.truthfulness_ok,
        result.completeness_ok,
        result.change_ok,
        result.coverage_ok,
        result.score_after,
        result.change_fraction,
        -len(result.issues),
    )
    old_rank = tuple(state.get("best_rank") or ())
    is_best = not old_rank or rank >= old_rank
    best_payload: dict[str, Any] = {
        "best_cv": rebuilt.model_dump() if is_best else state.get("best_cv"),
        "best_score": result.score_after if is_best else state.get("best_score", 0),
        "best_change_fraction": (
            result.change_fraction
            if is_best
            else state.get("best_change_fraction", 0.0)
        ),
        "best_issue_count": (
            len(result.issues) if is_best else state.get("best_issue_count", 0)
        ),
        "best_rank": rank if is_best else old_rank,
    }

    before_plan = build_match_plan(original, job)
    after_plan = build_match_plan(rebuilt, job)
    keywords_added = [
        keyword
        for keyword in after_plan.present_keywords
        if keyword not in before_plan.present_keywords
    ]
    changes = _changes_summary(
        original,
        rebuilt,
        change_fraction=result.change_fraction,
        keywords_added=keywords_added,
        unsupported=after_plan.unsupported_keywords,
        truthfulness_ok=result.truthfulness_ok,
    )

    if result.ok:
        return {
            **best_payload,
            "verification_issues": [],
            "match_score_after": result.score_after,
            "keywords_added": keywords_added,
            "keywords_missing_unsupported": after_plan.unsupported_keywords,
            "changes_summary": changes,
            "status": "completed",
        }

    if loop < max_loops:
        return {
            **best_payload,
            "verification_issues": result.issues,
            "rewrite_feedback": result.issues,
            "match_score_after": result.score_after,
            "keywords_added": keywords_added,
            "keywords_missing_unsupported": after_plan.unsupported_keywords,
            "status": "rewriting",
        }

    selected_payload = state.get("best_cv") if not is_best else rebuilt.model_dump()
    selected = CVData.model_validate(selected_payload or rebuilt.model_dump())
    selected_result = verify_rewrite(
        original,
        selected,
        job,
        match_score_before=before,
        original_raw_text=state.get("raw_cv_text") or "",
    )
    selected_plan = build_match_plan(selected, job)
    selected_score = selected_result.score_after
    selected_added = [
        keyword
        for keyword in selected_plan.present_keywords
        if keyword not in before_plan.present_keywords
    ]
    selected_changes = _changes_summary(
        original,
        selected,
        change_fraction=selected_result.change_fraction,
        keywords_added=selected_added,
        unsupported=selected_plan.unsupported_keywords,
        truthfulness_ok=selected_result.truthfulness_ok,
    )
    warnings = _warnings(
        state,
        *[f"Verification: {issue}" for issue in selected_result.issues],
        f"The best available version was kept after {loop} rewrite pass(es).",
    )
    return {
        **best_payload,
        "rebuilt_cv": selected.model_dump(),
        "verification_issues": result.issues,
        "match_score_after": selected_score,
        "keywords_added": selected_added,
        "keywords_missing_unsupported": selected_plan.unsupported_keywords,
        "changes_summary": selected_changes,
        "warnings": warnings,
        "status": "completed_with_warnings",
    }


def _route_after_verify(state: CVState) -> str:
    if state.get("error"):
        return "render"
    if state.get("status") == "rewriting":
        return "rewrite_sections"
    return "render"


@_guarded
def render(state: CVState) -> dict[str, Any]:
    cv = CVData.model_validate(state.get("rebuilt_cv") or {})
    original = CVData.model_validate(state.get("structured_cv") or {})
    ats_output = render_ats_text(cv)
    original_ats_output = render_ats_text(original)
    pdf_bytes = render_pdf(cv)
    docx_bytes = render_docx(cv)
    return {
        "ats_output": ats_output,
        "original_ats_output": original_ats_output,
        "output_pdf_bytes": pdf_bytes,
        "output_docx_bytes": docx_bytes,
    }


@_guarded
def persist_result(state: CVState) -> dict[str, Any]:
    error = state.get("error")
    warnings = list(state.get("warnings") or [])
    status = "failed" if error else (state.get("status") or "completed")
    if status == "completed" and warnings:
        status = "completed_with_warnings"

    rebuilt_payload = state.get("rebuilt_cv") or {}
    ats_output = state.get("ats_output") or ""
    pdf_bytes = state.get("output_pdf_bytes") or b""
    session_id: int | None = None

    try:
        session_id = insert_session(
            original_filename=state.get("original_filename") or "uploaded_cv.pdf",
            raw_cv_text=state.get("raw_cv_text") or "",
            job_description=state.get("job_description") or "",
            structured_cv=state.get("structured_cv"),
            job_analysis=state.get("job_analysis"),
            rebuilt_cv=json.dumps(rebuilt_payload, ensure_ascii=False),
            ats_output=ats_output,
            status=status,
            match_score_before=state.get("match_score_before"),
            match_score_after=state.get("match_score_after"),
            changes_summary=state.get("changes_summary") or [],
            warnings=warnings,
            pdf_bytes=pdf_bytes or None,
        )
    except Exception as exc:  # noqa: BLE001 - never discard a generated CV
        logger.exception("Could not persist the CV session: %s", exc)
        warnings.append(
            "The CV was generated but could not be saved to the session history."
        )
        if status == "completed":
            status = "completed_with_warnings"

    return {
        "session_id": session_id,
        "status": status,
        "warnings": warnings,
        "changes_summary": state.get("changes_summary") or [],
        "error": error,
    }


def build_graph():
    builder = StateGraph(CVState)
    builder.add_node("ingest_cv", ingest_cv)
    builder.add_node("parse_cv", parse_cv)
    builder.add_node("analyse_job", analyse_job)
    builder.add_node("gap_analysis", gap_analysis_node)
    builder.add_node("rewrite_sections", rewrite_sections)
    builder.add_node("verify", verify)
    builder.add_node("render", render)
    builder.add_node("persist_result", persist_result)

    builder.add_edge(START, "ingest_cv")
    builder.add_edge("ingest_cv", "parse_cv")
    builder.add_edge("parse_cv", "analyse_job")
    builder.add_edge("analyse_job", "gap_analysis")
    builder.add_edge("gap_analysis", "rewrite_sections")
    builder.add_edge("rewrite_sections", "verify")
    builder.add_conditional_edges(
        "verify",
        _route_after_verify,
        {"rewrite_sections": "rewrite_sections", "render": "render"},
    )
    builder.add_edge("render", "persist_result")
    builder.add_edge("persist_result", END)
    return builder.compile()


compiled_graph = build_graph()
