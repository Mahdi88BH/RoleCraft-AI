"""Lazy initialisation of the Groq and Gemini chat models.

Groq is used for fast, deterministic extraction/structuring tasks.
Gemini is used for higher-quality rewriting and ATS formatting.
API keys are always read from the environment; nothing is hard-coded.
"""

from __future__ import annotations

import logging
import os
from functools import lru_cache

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq

load_dotenv()

logger = logging.getLogger(__name__)

DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
#DEFAULT_GEMINI_MODEL = "gemini-3.1-pro-preview"


def _require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(
            f"{name} is not set. Add it to your environment or .env file."
        )
    return value


@lru_cache(maxsize=1)
def get_groq_llm() -> ChatGroq:
    """Return a cached ChatGroq client for extraction/structuring tasks."""
    _require_env("GROQ_API_KEY")
    model = os.getenv("GROQ_MODEL", DEFAULT_GROQ_MODEL).strip() or DEFAULT_GROQ_MODEL
    logger.info("Initialising Groq model: %s", model)
    return ChatGroq(model=model, temperature=0.0)


@lru_cache(maxsize=1)
def get_gemini_llm() -> ChatGoogleGenerativeAI:
    """Return a cached Gemini client for rewriting and ATS formatting."""
    _require_env("GOOGLE_API_KEY")
    model = os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL
    logger.info("Initialising Gemini model: %s", model)
    return ChatGoogleGenerativeAI(model=model, temperature=0.2)


def clear_llm_cache() -> None:
    """Clear cached clients (useful in tests or after changing env vars)."""
    get_groq_llm.cache_clear()
    get_gemini_llm.cache_clear()
