"""
FastAPI application – Document Parser MVP

Endpoints
---------
GET  /health          → liveness check
POST /parse           → upload a PDF or TXT and receive structured JSON
"""
from __future__ import annotations

import logging
import sys

from fastapi import FastAPI, File, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware

from app.bigquery_logger import log_parse_event
from app.config import settings
from app.llm_client import parse_document
from app.models import ParseResponse
from app.preprocessing import extract_text
from app.sanitizer import sanitize_text

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    stream=sys.stdout,
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Document Parser MVP",
    description=(
        "Upload a PDF or TXT document and receive structured data extracted "
        "by Gemini 1.5 Flash. Every request is audited in BigQuery."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],       # tighten in production
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/health", tags=["ops"])
def health() -> dict:
    """Liveness check."""
    return {"status": "ok", "env": settings.app_env}


@app.post(
    "/parse",
    response_model=ParseResponse,
    summary="Parse a document (PDF or TXT)",
    tags=["parsing"],
)
async def parse_endpoint(
    file: UploadFile = File(..., description="PDF or TXT document to parse"),
) -> ParseResponse:
    """
    Pipeline:
    1. Read the uploaded file bytes.
    2. Extract plain text (PDF or TXT).
    3. Sanitize PII.
    4. Call Gemini with a JSON Schema for structured output.
    5. Validate the response against the Pydantic model.
    6. Log the full interaction to BigQuery.
    7. Return the ParseResponse to the caller.
    """
    filename = file.filename or "unknown"
    logger.info("Received file: %s (%s)", filename, file.content_type)

    # -- 1. Read bytes -------------------------------------------------------
    try:
        raw_bytes = await file.read()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not read uploaded file: {exc}",
        )

    # -- 2. Extract text -----------------------------------------------------
    try:
        plain_text = extract_text(raw_bytes, filename)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=str(exc),
        )
    except Exception as exc:
        logger.error("Text extraction failed for '%s': %s", filename, exc)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Text extraction error: {exc}",
        )

    # -- 3. Sanitize PII -----------------------------------------------------
    sanitized_text, redacted_items = sanitize_text(plain_text)
    if redacted_items:
        logger.info("PII redacted (%d items) from '%s'.", len(redacted_items), filename)

    # -- 4 + 5. LLM call + validation ----------------------------------------
    llm_result = parse_document(sanitized_text)

    # -- 6. BigQuery audit log -----------------------------------------------
    bq_status = "SUCCESS" if llm_result.error is None else "ERROR"
    parse_id  = log_parse_event(
        filename=filename,
        status=bq_status,
        prompt=llm_result.prompt,
        raw_llm_response=llm_result.raw_response,
        parsed_data=llm_result.document_data,
        prompt_tokens=llm_result.prompt_tokens,
        output_tokens=llm_result.output_tokens,
        latency_ms=llm_result.latency_ms,
        error_message=llm_result.error,
    )
    logger.info("Logged event parse_id=%s status=%s latency=%.0fms", parse_id, bq_status, llm_result.latency_ms)

    # -- 7. Response ---------------------------------------------------------
    return ParseResponse(
        status=bq_status,
        parsed_data=llm_result.document_data,
        error_message=llm_result.error,
        prompt_tokens=llm_result.prompt_tokens,
        output_tokens=llm_result.output_tokens,
        latency_ms=llm_result.latency_ms,
    )
