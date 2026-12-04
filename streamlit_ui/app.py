"""Streamlit front-end for the CV Rebuilder.

This app only talks to the FastAPI cv_service over HTTP; it never accesses
PostgreSQL or the LangGraph workflow directly.
"""

from __future__ import annotations

import os
from typing import Any

import requests
import streamlit as st

CV_SERVICE_URL = os.getenv("CV_SERVICE_URL", "http://localhost:8000").rstrip("/")
REQUEST_TIMEOUT = int(os.getenv("CV_REQUEST_TIMEOUT", "600"))

st.set_page_config(page_title="CV Rebuilder", layout="wide")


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


# ---------------------------------------------------------------------------
# Sidebar: previous sessions
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("Previous sessions")
    if st.button("Refresh history"):
        cached_sessions(force=True)

    sessions, sessions_error = cached_sessions()
    if sessions_error:
        st.caption("History unavailable right now.")
    elif not sessions:
        st.caption("No sessions yet.")
    else:
        for session in sessions:
            created = (session.get("created_at") or "")[:19].replace("T", " ")
            label = (
                f"#{session.get('id')} · {session.get('status', 'unknown')}\n"
                f"{created} · {session.get('original_filename') or 'resume.pdf'}"
            )
            if st.button(label, key=f"session_{session.get('id')}"):
                detail, error = fetch_session(int(session["id"]))
                if error:
                    st.error(f"Could not load session: {error}")
                else:
                    st.session_state["selected_session"] = detail
                    st.session_state.pop("last_result", None)
                    st.rerun()


# ---------------------------------------------------------------------------
# Main form
# ---------------------------------------------------------------------------
st.title("CV Rebuilder")
st.caption(
    "Upload an existing CV and a target job description. The service rewrites "
    "the CV with relevant keywords and returns an ATS-friendly plain-text file."
)

uploaded_file = st.file_uploader("Upload your existing CV (PDF only)", type=["pdf"])
job_description = st.text_area(
    "Target job description",
    height=240,
    placeholder="Paste the full job description here...",
)

rebuild_clicked = st.button("Rebuild CV", type="primary")

if rebuild_clicked:
    if uploaded_file is None:
        st.error("Please upload a PDF CV before rebuilding.")
    elif not job_description.strip():
        st.error("Please paste the target job description before rebuilding.")
    else:
        with st.spinner("Rebuilding your CV. This can take a minute or two..."):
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
                    data={"job_description": job_description.strip()},
                    timeout=REQUEST_TIMEOUT,
                )
                if response.status_code == 200:
                    st.session_state["last_result"] = response.json()
                    st.session_state.pop("selected_session", None)
                    st.session_state.pop("sessions_cache", None)
                else:
                    st.error(
                        f"CV rebuild failed ({response.status_code}): "
                        f"{detail_message(response)}"
                    )
            except requests.exceptions.Timeout:
                st.error(
                    "The request timed out while waiting for the CV service. "
                    "Please try again."
                )
            except requests.exceptions.RequestException as exc:
                st.error(
                    f"Could not reach the CV service at {CV_SERVICE_URL}: {exc}"
                )


# ---------------------------------------------------------------------------
# Result / selected history
# ---------------------------------------------------------------------------
result = st.session_state.get("last_result")
selected = st.session_state.get("selected_session")

active: dict[str, Any] | None = result or selected
if active is not None:
    if selected is not None and result is None:
        st.info(f"Viewing saved session #{selected.get('id')}.")

    if active.get("warning"):
        st.warning(active["warning"])
    if active.get("error"):
        st.error(active["error"])

    output = active.get("ats_output") or ""
    if output:
        session_id = active.get("id") or active.get("session_id")
        if session_id is not None:
            st.caption(
                f"Session #{session_id} · status: {active.get('status', 'unknown')}"
            )

        st.subheader("ATS-ready CV")
        st.text_area(
            "Final CV",
            value=output,
            height=520,
            disabled=True,
            label_visibility="collapsed",
        )

        original_name = active.get("original_filename") or "resume.pdf"
        stem = os.path.splitext(os.path.basename(original_name))[0] or "resume"
        st.download_button(
            "Download as .txt",
            data=output,
            file_name=f"{stem}_ats.txt",
            mime="text/plain",
        )
    else:
        st.info("This session does not contain an ATS output.")
