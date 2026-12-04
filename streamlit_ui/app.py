"""Streamlit front-end for the CV Rebuilder.

This app only talks to the FastAPI cv_service over HTTP; it never accesses
PostgreSQL or the LangGraph workflow directly.
"""

from __future__ import annotations

import difflib
import os
from typing import Any

import requests
import streamlit as st

CV_SERVICE_URL = os.getenv("CV_SERVICE_URL", "http://localhost:8000").rstrip("/")
REQUEST_TIMEOUT = int(os.getenv("CV_REQUEST_TIMEOUT", "600"))

st.set_page_config(
    page_title="CV Rebuilder",
    layout="wide",
    initial_sidebar_state="expanded",
)

_CSS = """
<style>
:root {
    --ink: #1B1F23;
    --paper: #F6F4EF;
    --surface: #FFFFFF;
    --accent: #8C1D2F;
    --muted: #6B6F6A;
}

.stApp {
    background: var(--paper);
}

[data-testid="stHeader"] {
    background: transparent;
}

.block-container {
    max-width: 1180px;
    padding-top: 2.2rem;
    padding-bottom: 3rem;
}

h1, h2, h3 {
    font-family: "Iowan Old Style", "Palatino Linotype", Palatino, Georgia, serif;
    color: var(--ink);
    letter-spacing: -0.015em;
}

.app-title {
    font-family: "Iowan Old Style", "Palatino Linotype", Palatino, Georgia, serif;
    color: var(--ink);
    font-size: 2.65rem;
    line-height: 1.04;
    letter-spacing: -0.02em;
    margin: 0 0 0.35rem;
}

.app-subtitle {
    color: var(--muted);
    font-size: 1.02rem;
    line-height: 1.55;
    max-width: 72ch;
    margin: 0 0 1.8rem;
}

.step-label {
    display: flex;
    align-items: baseline;
    gap: 0.55rem;
    margin: 0 0 0.6rem;
    color: var(--ink);
    font-size: 0.86rem;
    font-weight: 700;
    letter-spacing: 0.01em;
}

.step-num {
    font-family: "Iowan Old Style", "Palatino Linotype", Palatino, Georgia, serif;
    color: var(--accent);
    font-size: 1.3rem;
    line-height: 1;
}

.proof-head {
    border-left: 3px solid var(--accent);
    padding-left: 0.9rem;
    margin-bottom: 1rem;
}

.proof-title {
    font-family: "Iowan Old Style", "Palatino Linotype", Palatino, Georgia, serif;
    color: var(--ink);
    font-size: 1.45rem;
    line-height: 1.2;
    margin: 0;
}

.proof-meta {
    color: var(--muted);
    font-size: 0.84rem;
    line-height: 1.45;
    margin: 0.3rem 0 0;
}

.proof-empty {
    color: var(--muted);
    font-size: 0.98rem;
    line-height: 1.65;
    padding: 0.6rem 0;
}

.proof-empty strong {
    color: var(--ink);
}

.stTextArea textarea {
    background: var(--surface);
    border-radius: 6px;
    font-family: "Iowan Old Style", "Palatino Linotype", Palatino, Georgia, serif;
    font-size: 0.95rem;
    line-height: 1.55;
}

.stButton > button,
.stDownloadButton > button {
    border-radius: 6px;
    font-weight: 650;
}

.stButton > button:focus-visible,
.stDownloadButton > button:focus-visible,
.stTextArea textarea:focus-visible {
    outline: 3px solid rgba(140, 29, 47, 0.30);
    outline-offset: 2px;
}

[data-testid="stSidebar"] {
    border-right: 1px solid rgba(27, 31, 35, 0.10);
}

[data-testid="stSidebar"] .stButton > button {
    justify-content: flex-start;
    text-align: left;
}

.side-title {
    font-family: "Iowan Old Style", "Palatino Linotype", Palatino, Georgia, serif;
    color: var(--ink);
    font-size: 1.25rem;
    margin: 0 0 0.2rem;
}

.side-note {
    color: var(--muted);
    font-size: 0.84rem;
    line-height: 1.45;
    margin: 0 0 0.8rem;
}
</style>
"""

st.markdown(_CSS, unsafe_allow_html=True)


def fetch_sessions() -> tuple[list[dict[str, Any]], str | None]:
    try:
        response = requests.get(
            f"{CV_SERVICE_URL}/sessions", params={"limit": 25}, timeout=10
        )
        response.raise_for_status()
        return response.json().get("sessions", []), None
    except requests.exceptions.RequestException as exc:
        return [], str(exc)


def fetch_session(session_id: int) -> tuple[dict[str, Any] | None, str | None]:
    try:
        response = requests.get(
            f"{CV_SERVICE_URL}/sessions/{session_id}", timeout=15
        )
        response.raise_for_status()
        return response.json(), None
    except requests.exceptions.RequestException as exc:
        return None, str(exc)


def cached_sessions(force: bool = False) -> tuple[list[dict[str, Any]], str | None]:
    if force or "sessions_cache" not in st.session_state:
        sessions, error = fetch_sessions()
        st.session_state["sessions_cache"] = sessions
        st.session_state["sessions_error"] = error
    return (
        st.session_state.get("sessions_cache", []),
        st.session_state.get("sessions_error"),
    )


def detail_message(response: requests.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return response.text or f"HTTP {response.status_code}"
    detail = payload.get("detail", payload) if isinstance(payload, dict) else payload
    if isinstance(detail, (dict, list)):
        return str(detail)
    return str(detail)


@st.cache_data(show_spinner=False, ttl=600)
def fetch_document(session_id: int, kind: str) -> tuple[bytes | None, str | None]:
    """Fetch a generated PDF/DOCX from the backend, not from the browser."""
    try:
        response = requests.get(
            f"{CV_SERVICE_URL}/sessions/{session_id}/{kind}", timeout=60
        )
        if response.status_code == 404:
            return None, f"No {kind.upper()} is available for this session."
        response.raise_for_status()
        return response.content, None
    except requests.exceptions.RequestException as exc:
        return None, f"Could not fetch the {kind.upper()}: {exc}"


def document_bytes(
    session_id: int | None, kind: str
) -> tuple[bytes | None, str | None]:
    if session_id is None:
        return None, "Run a rebuild to generate a downloadable file."
    return fetch_document(int(session_id), kind)


def download_stem(active: dict[str, Any]) -> str:
    original = active.get("original_filename") or "resume.pdf"
    stem = os.path.splitext(os.path.basename(original))[0] or "resume"
    return "".join(
        character if character.isalnum() or character in "-_" else "_"
        for character in stem
    )[:80] or "resume"


def render_unified_diff(original: str, tailored: str) -> str:
    diff = difflib.unified_diff(
        original.splitlines(),
        tailored.splitlines(),
        fromfile="Original CV",
        tofile="Tailored CV",
        lineterm="",
    )
    return "\n".join(diff) or "No line-level changes detected."


# ---------------------------------------------------------------------------
# Sidebar: previous sessions
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown(
        '<div class="side-title">Session archive</div>', unsafe_allow_html=True
    )
    st.markdown(
        '<div class="side-note">Reopen a previous rebuild or refresh the list.</div>',
        unsafe_allow_html=True,
    )

    if st.button("Refresh history", use_container_width=True):
        cached_sessions(force=True)

    sessions, sessions_error = cached_sessions()
    if sessions_error:
        st.caption("History unavailable right now.")
    elif not sessions:
        st.caption("No saved sessions yet. Your rebuilds will appear here.")
    else:
        for session in sessions:
            created = (session.get("created_at") or "")[:19].replace("T", " ")
            scores = ""
            if (
                session.get("match_score_before") is not None
                and session.get("match_score_after") is not None
            ):
                scores = (
                    f" · {session['match_score_before']}%→"
                    f"{session['match_score_after']}%"
                )
            label = (
                f"#{session.get('id')} · {session.get('status', 'unknown')}{scores}\n"
                f"{created} · {session.get('original_filename') or 'resume.pdf'}"
            )
            if st.button(
                label,
                key=f"session_{session.get('id')}",
                use_container_width=True,
            ):
                detail, error = fetch_session(int(session["id"]))
                if error:
                    st.error(f"Could not load session: {error}")
                else:
                    st.session_state["selected_session"] = detail
                    st.session_state.pop("last_result", None)
                    st.rerun()


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------
st.markdown('<div class="app-title">CV Rebuilder</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="app-subtitle">Turn an existing CV into a focused, '
    "ATS-readable draft for a specific role. Add your CV and the job "
    "description on the left; your rebuilt draft appears on the right.</div>",
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Workbench: brief on the left, proof on the right
# ---------------------------------------------------------------------------
left, right = st.columns([5, 7], gap="large")

with left:
    with st.container(border=True):
        st.markdown(
            '<div class="step-label"><span class="step-num">01</span> '
            "Your current CV</div>",
            unsafe_allow_html=True,
        )

        with st.form("rebuild_form", clear_on_submit=False):
            uploaded_file = st.file_uploader(
                "Upload your existing CV (PDF only)", type=["pdf"]
            )
            st.markdown(
                '<div class="step-label" style="margin-top: 0.65rem">'
                '<span class="step-num">02</span> Target role</div>',
                unsafe_allow_html=True,
            )
            job_description = st.text_area(
                "Target job description",
                height=250,
                placeholder="Paste the full job description here...",
            )
            output_language = st.text_input(
                "Output language (optional)",
                placeholder="e.g. English, Français, العربية",
                help="Leave blank to keep the CV's original language.",
            )
            rebuild_clicked = st.form_submit_button(
                "Rebuild CV", type="primary", use_container_width=True
            )

    if rebuild_clicked:
        if uploaded_file is None:
            st.error("Please upload a PDF CV before rebuilding.")
        elif not job_description.strip():
            st.error("Please paste the target job description before rebuilding.")
        else:
            with st.status(
                "Rebuilding your CV. This can take a minute or two...",
                expanded=True,
            ) as status:
                steps = [
                    "Parse the CV",
                    "Analyse the job",
                    "Match supported evidence",
                    "Rewrite sections",
                    "Verify truthfulness and coverage",
                    "Render PDF and DOCX",
                ]
                step_slots = [st.empty() for _ in steps]
                for slot, label in zip(step_slots, steps):
                    slot.write(f"[ ] {label}")
                st.caption(
                    "The service runs these steps in order and reports any "
                    "verification warnings with the result."
                )
                try:
                    response = requests.post(
                        f"{CV_SERVICE_URL}/rebuild-cv",
                        files={
                            "cv_file": (
                                uploaded_file.name,
                                uploaded_file.getvalue(),
                                "application/pdf",
                            )
                        },
                        data={
                            "job_description": job_description.strip(),
                            "output_language": output_language.strip(),
                        },
                        timeout=REQUEST_TIMEOUT,
                    )
                    if response.status_code == 200:
                        st.session_state["last_result"] = response.json()
                        st.session_state.pop("selected_session", None)
                        st.session_state.pop("sessions_cache", None)
                        for slot, label in zip(step_slots, steps):
                            slot.write(f"[done] {label}")
                        status.update(
                            label="CV rebuilt successfully.", state="complete"
                        )
                    else:
                        st.error(
                            f"CV rebuild failed ({response.status_code}): "
                            f"{detail_message(response)}"
                        )
                        status.update(label="CV rebuild failed.", state="error")
                except requests.exceptions.Timeout:
                    st.error(
                        "The request timed out while waiting for the CV service. "
                        "Please try again."
                    )
                    status.update(label="CV rebuild timed out.", state="error")
                except requests.exceptions.RequestException as exc:
                    st.error(
                        f"Could not reach the CV service at {CV_SERVICE_URL}: {exc}"
                    )
                    status.update(
                        label="Could not reach the CV service.", state="error"
                    )


# ---------------------------------------------------------------------------
# Result / selected history
# ---------------------------------------------------------------------------
result = st.session_state.get("last_result")
selected = st.session_state.get("selected_session")

active: dict[str, Any] | None = result or selected

with right:
    with st.container(border=True):
        st.markdown(
            '<div class="proof-head">'
            '<div class="step-label"><span class="step-num">03</span> '
            "Tailored result</div>"
            '<p class="proof-title">Your rebuilt CV</p>'
            '<p class="proof-meta">Verified content · selectable PDF and DOCX · '
            "honest keyword gaps</p>"
            "</div>",
            unsafe_allow_html=True,
        )

        if active is None:
            st.markdown(
                '<div class="proof-empty">'
                "<p><strong>No draft yet.</strong> Add your current CV and the "
                "role you are targeting, then choose <strong>Rebuild CV</strong>.</p>"
                "<p>The finished draft will appear here with a before/after diff "
                "and downloads.</p>"
                "</div>",
                unsafe_allow_html=True,
            )
        else:
            if selected is not None and result is None:
                st.info(f"Viewing saved session #{selected.get('id')}.")

            status_value = str(active.get("status") or "unknown")
            warnings = list(active.get("warnings") or [])
            if not warnings and active.get("warning"):
                warnings = [active["warning"]]
            if status_value == "completed_with_warnings":
                st.warning(
                    "This CV was rebuilt with warnings. Review the notes below "
                    "before sending it."
                )
            for warning in warnings:
                st.warning(warning)
            if active.get("error"):
                st.error(active["error"])

            before = active.get("match_score_before")
            after = active.get("match_score_after")
            metric_cols = st.columns(3)
            metric_cols[0].metric(
                "Match before",
                f"{before}%" if before is not None else "—",
            )
            delta = (
                f"{int(after) - int(before):+d} pts"
                if before is not None and after is not None
                else None
            )
            metric_cols[1].metric(
                "Match after",
                f"{after}%" if after is not None else "—",
                delta=delta,
            )
            metric_cols[2].metric(
                "Status", status_value.replace("_", " ").title()
            )

            changes = active.get("changes_summary") or []
            if changes:
                with st.expander("What changed and why", expanded=True):
                    for item in changes:
                        st.write(f"- {item}")

            added = active.get("keywords_added") or []
            missing = active.get("keywords_missing_unsupported") or []
            if added or missing:
                keyword_left, keyword_right = st.columns(2)
                with keyword_left:
                    st.markdown("**Keywords emphasised**")
                    st.write(", ".join(added) if added else "None detected.")
                with keyword_right:
                    st.markdown("**Honest gaps not claimed**")
                    st.write(", ".join(missing) if missing else "None.")

            output = active.get("ats_output") or ""
            original = (
                active.get("original_ats_output")
                or active.get("raw_cv_text")
                or ""
            )
            if output:
                session_id = active.get("id") or active.get("session_id")
                meta_col, action_col = st.columns([3, 4])
                with meta_col:
                    if session_id is not None:
                        st.caption(
                            f"Session #{session_id} · status: {status_value}"
                        )
                with action_col:
                    pdf_bytes, pdf_error = document_bytes(session_id, "pdf")
                    docx_bytes, docx_error = document_bytes(session_id, "docx")
                    download_cols = st.columns(3)
                    with download_cols[0]:
                        if pdf_bytes is not None:
                            st.download_button(
                                data=pdf_bytes,
                                file_name=f"{download_stem(active)}_tailored.pdf",
                                mime="application/pdf",
                                label="Download PDF",
                                use_container_width=True,
                            )
                        elif pdf_error:
                            st.caption(pdf_error)
                    with download_cols[1]:
                        if docx_bytes is not None:
                            st.download_button(
                                data=docx_bytes,
                                file_name=f"{download_stem(active)}_tailored.docx",
                                mime=(
                                    "application/vnd.openxmlformats-officedocument."
                                    "wordprocessingml.document"
                                ),
                                label="Download DOCX",
                                use_container_width=True,
                            )
                        elif docx_error:
                            st.caption(docx_error)
                    with download_cols[2]:
                        st.download_button(
                            data=output,
                            file_name=f"{download_stem(active)}_tailored.txt",
                            mime="text/plain",
                            label="Download text",
                            use_container_width=True,
                        )

                st.markdown("**Before / after**")
                if original:
                    original_col, tailored_col = st.columns(2, gap="medium")
                    with original_col:
                        st.caption("Original CV")
                        st.text_area(
                            "Original CV",
                            value=original,
                            height=430,
                            disabled=True,
                            label_visibility="collapsed",
                            key=f"original_{session_id or 'latest'}",
                        )
                    with tailored_col:
                        st.caption("Tailored CV")
                        st.text_area(
                            "Tailored CV",
                            value=output,
                            height=430,
                            disabled=True,
                            label_visibility="collapsed",
                            key=f"tailored_{session_id or 'latest'}",
                        )
                    with st.expander("Unified diff", expanded=False):
                        st.code(
                            render_unified_diff(original, output),
                            language="diff",
                        )
                else:
                    st.text_area(
                        "Final CV (ATS plain text)",
                        value=output,
                        height=430,
                        disabled=True,
                        label_visibility="collapsed",
                        key=f"final_{session_id or 'latest'}",
                    )
            else:
                st.info("This session does not contain an ATS output.")
