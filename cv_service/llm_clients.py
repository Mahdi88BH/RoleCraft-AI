"""Lazy Groq clients plus retry/structured-output helpers.

Groq handles both extraction/structuring and higher-quality rewriting. API keys
are always read from the environment; nothing is hard-coded.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from functools import lru_cache
from typing import Any, TypeVar

from dotenv import load_dotenv
from langchain_groq import ChatGroq
from pydantic import BaseModel, ValidationError

load_dotenv()

logger = logging.getLogger(__name__)

DEFAULT_GROQ_EXTRACT_MODEL = "openai/gpt-oss-20b"
# Groq lists openai/gpt-oss-120b as a production model. The older
# llama-3.3-70b-versatile is Enterprise-only and shut down for self-serve
# tiers (August 2026), so gpt-oss-120b is the stronger generally available
# rewrite model.
DEFAULT_GROQ_REWRITE_MODEL = "openai/gpt-oss-120b"

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class EmptyLLMResponse(RuntimeError):
    """Raised when a model returns no usable content."""


def _require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(
            f"{name} is not set. Add it to your environment or .env file."
        )
    return value


def _timeout() -> float:
    raw = os.getenv("GROQ_TIMEOUT", "60").strip()
    try:
        return max(float(raw), 5.0)
    except ValueError:
        return 60.0


@lru_cache(maxsize=2)
def get_groq_llm(model_type: str = "extract") -> ChatGroq:
    """Return a cached ChatGroq client for extraction or rewriting."""
    _require_env("GROQ_API_KEY")

    if model_type == "extract":
        env_var = "GROQ_MODEL_EXTRACT"
        default_model = DEFAULT_GROQ_EXTRACT_MODEL
        temperature = 0.0
    elif model_type == "rewrite":
        env_var = "GROQ_MODEL_REWRITE"
        default_model = DEFAULT_GROQ_REWRITE_MODEL
        temperature = 0.3
    else:
        raise ValueError("Unknown model_type. Use 'extract' or 'rewrite'.")

    model = os.getenv(env_var, "").strip() or default_model
    logger.info("Initialising Groq %s model: %s", model_type, model)
    return ChatGroq(
        model=model,
        temperature=temperature,
        timeout=_timeout(),
        max_retries=2,
    )


def _message_text(response: Any) -> str:
    """Extract visible text, ignoring separate reasoning/thinking blocks."""
    content = getattr(response, "content", response)
    if isinstance(content, str):
        return content.strip()
    if not isinstance(content, (list, tuple)):
        return "" if content is None else str(content).strip()

    parts: list[str] = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
            continue
        if not isinstance(block, dict):
            continue
        block_type = str(block.get("type", "")).casefold()
        if "reasoning" in block_type or "thinking" in block_type:
            continue
        text = block.get("text") or block.get("content")
        if isinstance(text, str) and text.strip():
            parts.append(text.strip())
    return "\n".join(parts).strip()


def _has_content(response: Any) -> bool:
    if isinstance(response, (BaseModel, dict)):
        return True
    return bool(_message_text(response))


def invoke_with_retry(
    runnable: Any,
    messages: Any,
    *,
    attempts: int = 3,
    label: str = "LLM call",
) -> Any:
    """Invoke a LangChain runnable, retrying empty/failed responses."""
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            response = runnable.invoke(messages)
            if not _has_content(response):
                raise EmptyLLMResponse(f"{label} returned empty content.")
            return response
        except Exception as exc:  # noqa: BLE001 - retried below
            last_error = exc
            logger.warning(
                "%s failed on attempt %d/%d: %s", label, attempt + 1, attempts, exc
            )
            if attempt + 1 < attempts:
                time.sleep(min(0.5 * (2**attempt), 4.0))
    raise RuntimeError(f"{label} failed after {attempts} attempts: {last_error}")


def _strip_code_fences(text: str) -> str:
    text = re.sub(r"```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    return text.replace("```", "").strip()


def parse_json_model(text: str, schema: type[SchemaT]) -> SchemaT:
    """Parse a JSON object from model text and validate it with pydantic."""
    cleaned = _strip_code_fences(text)
    if not cleaned:
        raise EmptyLLMResponse("The model returned no JSON content.")

    decoder = json.JSONDecoder()
    candidates = [cleaned]
    for match in re.finditer(r"\{", cleaned):
        candidates.append(cleaned[match.start() :])

    errors: list[str] = []
    for candidate in candidates:
        try:
            value, _ = decoder.raw_decode(candidate.strip())
        except json.JSONDecodeError as exc:
            errors.append(str(exc))
            continue
        if not isinstance(value, dict):
            continue
        try:
            return schema.model_validate(value)
        except ValidationError as exc:
            errors.append(str(exc))
    detail = errors[-1] if errors else "no JSON object found"
    raise ValueError(f"Could not parse {schema.__name__} from model output: {detail}")


def structured_output(
    llm: Any,
    schema: type[SchemaT],
    messages: Any,
    *,
    label: str,
) -> SchemaT:
    """Ask for a pydantic schema, falling back to strict JSON parsing."""
    if hasattr(llm, "with_structured_output"):
        try:
            runnable = llm.with_structured_output(schema)
            response = invoke_with_retry(
                runnable, messages, label=f"{label} (structured)"
            )
            if isinstance(response, schema):
                return response
            if isinstance(response, BaseModel):
                return schema.model_validate(response.model_dump())
            if isinstance(response, dict):
                return schema.model_validate(response)
            return parse_json_model(_message_text(response), schema)
        except Exception as exc:  # noqa: BLE001 - fall back to JSON mode
            logger.warning(
                "%s structured output failed; falling back to JSON parsing: %s",
                label,
                exc,
            )

    response = invoke_with_retry(llm, messages, label=f"{label} (JSON)")
    return parse_json_model(_message_text(response), schema)


def clear_llm_cache() -> None:
    """Clear cached clients (useful in tests or after changing env vars)."""
    get_groq_llm.cache_clear()
