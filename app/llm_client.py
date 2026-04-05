"""
Vertex AI / Gemini integration.

Responsibilities
----------------
1. Build the structured prompt from extracted document text.
2. Call gemini-1.5-flash with a JSON Schema so the model returns valid JSON.
3. Parse and validate the raw response into a DocumentData instance.
4. Apply exponential backoff on rate-limit errors (HTTP 429 / ResourceExhausted).
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any

import vertexai
from vertexai.generative_models import (
    GenerationConfig,
    GenerativeModel,
    Part,
)

from app.config import settings
from app.models import DocumentData
from app.retry import exponential_backoff

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Module-level initialisation (lazy: only runs once on first import)
# ---------------------------------------------------------------------------

_model: GenerativeModel | None = None


def _get_model() -> GenerativeModel:
    global _model
    if _model is None:
        vertexai.init(project=settings.gcp_project, location=settings.gcp_location)
        _model = GenerativeModel(settings.gemini_model)
        logger.info("Vertex AI initialised: project=%s model=%s", settings.gcp_project, settings.gemini_model)
    return _model


# ---------------------------------------------------------------------------
# Prompt builder
# ---------------------------------------------------------------------------

_SYSTEM_PROMPT = """You are a document data-extraction assistant.
Given the raw text of a financial document, extract the structured information
and return it as a valid JSON object that matches the provided schema exactly.

Rules:
- Use ISO 8601 format for dates (YYYY-MM-DD).
- Use ISO 4217 uppercase codes for currency (e.g. USD, ARS, BRL, MXN).
- If a field cannot be determined, use reasonable defaults (empty list for
  line_items, 0.01 for total_amount if truly unknown).
- Do NOT include markdown fences or any text outside the JSON object.
"""

def _build_prompt(document_text: str) -> str:
    return (
        f"{_SYSTEM_PROMPT}\n\n"
        f"--- DOCUMENT TEXT ---\n{document_text}\n--- END ---"
    )


# ---------------------------------------------------------------------------
# LLM call (with retry)
# ---------------------------------------------------------------------------

@exponential_backoff(
    max_retries=settings.llm_max_retries,
    base_delay=settings.llm_base_delay,
    max_delay=settings.llm_max_delay,
)
def _call_gemini_raw(prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
    """
    Send *prompt* to Gemini and return a dict with:
      - raw_response (str)
      - usage_metadata (dict)
      - latency_ms (float)
    """
    model = _get_model()

    generation_config = GenerationConfig(
        temperature=0.0,          # deterministic for data extraction
        response_mime_type="application/json",
        response_schema=schema,
    )

    t0 = time.perf_counter()
    response = model.generate_content(
        [Part.from_text(prompt)],
        generation_config=generation_config,
    )
    latency_ms = (time.perf_counter() - t0) * 1000

    raw_text = response.text  # already a JSON string when mime_type=application/json
    usage   = response.usage_metadata

    return {
        "raw_response": raw_text,
        "latency_ms":   latency_ms,
        "usage": {
            "prompt_token_count":     getattr(usage, "prompt_token_count",     None),
            "candidates_token_count": getattr(usage, "candidates_token_count", None),
            "total_token_count":      getattr(usage, "total_token_count",      None),
        },
    }


# ---------------------------------------------------------------------------
# Public entry-point
# ---------------------------------------------------------------------------

class LLMResult:
    """Container for the result of one LLM parsing attempt."""

    __slots__ = (
        "document_data",
        "raw_response",
        "prompt",
        "prompt_tokens",
        "output_tokens",
        "latency_ms",
        "error",
    )

    def __init__(
        self,
        document_data: DocumentData | None,
        raw_response:  str,
        prompt:        str,
        prompt_tokens: int | None,
        output_tokens: int | None,
        latency_ms:    float,
        error:         str | None = None,
    ) -> None:
        self.document_data = document_data
        self.raw_response  = raw_response
        self.prompt        = prompt
        self.prompt_tokens = prompt_tokens
        self.output_tokens = output_tokens
        self.latency_ms    = latency_ms
        self.error         = error


def parse_document(document_text: str) -> LLMResult:
    """
    Extract structured data from *document_text* using Gemini.

    Never raises: errors are captured and returned inside LLMResult.error.
    """
    prompt = _build_prompt(document_text)
    schema = DocumentData.json_schema_for_llm()

    try:
        result = _call_gemini_raw(prompt, schema)
    except Exception as exc:
        logger.error("LLM call failed: %s", exc)
        return LLMResult(
            document_data=None,
            raw_response="",
            prompt=prompt,
            prompt_tokens=None,
            output_tokens=None,
            latency_ms=0.0,
            error=str(exc),
        )

    raw_response  = result["raw_response"]
    latency_ms    = result["latency_ms"]
    prompt_tokens = result["usage"]["prompt_token_count"]
    output_tokens = result["usage"]["candidates_token_count"]

    try:
        data_dict     = json.loads(raw_response)
        document_data = DocumentData.model_validate(data_dict)
        error: str | None = None
    except Exception as exc:
        logger.error("Response validation failed: %s | raw=%s", exc, raw_response[:500])
        document_data = None
        error = f"Validation error: {exc}"

    return LLMResult(
        document_data=document_data,
        raw_response=raw_response,
        prompt=prompt,
        prompt_tokens=prompt_tokens,
        output_tokens=output_tokens,
        latency_ms=latency_ms,
        error=error,
    )
