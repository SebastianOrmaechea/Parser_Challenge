"""
BigQuery audit-log integration.

Each call to `log_parse_event` inserts one row into the configured table.
The table is created automatically on first use if it does not exist.

Row schema
----------
parse_id        STRING   REQUIRED   – UUID for this parsing event
filename        STRING   NULLABLE   – Original uploaded filename
status          STRING   REQUIRED   – SUCCESS | ERROR
prompt          STRING   NULLABLE   – Full prompt sent to the LLM
raw_llm_response STRING  NULLABLE   – Raw text returned by the LLM
parsed_json     JSON     NULLABLE   – Validated DocumentData as JSON string
prompt_tokens   INTEGER  NULLABLE
output_tokens   INTEGER  NULLABLE
latency_ms      FLOAT    NULLABLE
error_message   STRING   NULLABLE
created_at      TIMESTAMP REQUIRED  – Event timestamp (UTC)
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from app.config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# BigQuery schema
# ---------------------------------------------------------------------------

_BQ_SCHEMA = [
    {"name": "parse_id",          "type": "STRING",    "mode": "REQUIRED"},
    {"name": "filename",          "type": "STRING",    "mode": "NULLABLE"},
    {"name": "status",            "type": "STRING",    "mode": "REQUIRED"},
    {"name": "prompt",            "type": "STRING",    "mode": "NULLABLE"},
    {"name": "raw_llm_response",  "type": "STRING",    "mode": "NULLABLE"},
    {"name": "parsed_json",       "type": "STRING",    "mode": "NULLABLE"},
    {"name": "prompt_tokens",     "type": "INTEGER",   "mode": "NULLABLE"},
    {"name": "output_tokens",     "type": "INTEGER",   "mode": "NULLABLE"},
    {"name": "latency_ms",        "type": "FLOAT",     "mode": "NULLABLE"},
    {"name": "error_message",     "type": "STRING",    "mode": "NULLABLE"},
    {"name": "created_at",        "type": "TIMESTAMP", "mode": "REQUIRED"},
]


# ---------------------------------------------------------------------------
# Client singleton
# ---------------------------------------------------------------------------

_bq_client = None


def _get_client():
    global _bq_client
    if _bq_client is None:
        from google.cloud import bigquery
        _bq_client = bigquery.Client(project=settings.gcp_project)
    return _bq_client


def _ensure_table(client) -> str:
    """Create dataset + table if they do not exist. Returns the full table id."""
    from google.cloud import bigquery

    dataset_ref = client.dataset(settings.bq_dataset)
    try:
        client.get_dataset(dataset_ref)
    except Exception:
        client.create_dataset(bigquery.Dataset(dataset_ref))
        logger.info("Created BigQuery dataset: %s", settings.bq_dataset)

    table_id  = f"{settings.gcp_project}.{settings.bq_dataset}.{settings.bq_table}"
    try:
        client.get_table(table_id)
    except Exception:
        schema = [
            bigquery.SchemaField(f["name"], f["type"], mode=f["mode"])
            for f in _BQ_SCHEMA
        ]
        table = bigquery.Table(table_id, schema=schema)
        client.create_table(table)
        logger.info("Created BigQuery table: %s", table_id)

    return table_id


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def log_parse_event(
    *,
    filename:       str | None,
    status:         str,
    prompt:         str | None        = None,
    raw_llm_response: str | None      = None,
    parsed_data:    Any               = None,  # DocumentData instance or None
    prompt_tokens:  int | None        = None,
    output_tokens:  int | None        = None,
    latency_ms:     float | None      = None,
    error_message:  str | None        = None,
) -> str:
    """
    Insert one audit row into BigQuery.

    Returns the parse_id (UUID string) for reference.
    Never raises: errors are logged internally.
    """
    parse_id = str(uuid.uuid4())
    now_utc  = datetime.now(timezone.utc).isoformat()

    parsed_json_str: str | None = None
    if parsed_data is not None:
        try:
            parsed_json_str = json.dumps(parsed_data.to_bq_dict(), default=str)
        except Exception as exc:
            logger.warning("Could not serialise parsed_data to JSON: %s", exc)

    row: dict[str, Any] = {
        "parse_id":         parse_id,
        "filename":         filename,
        "status":           status,
        "prompt":           prompt,
        "raw_llm_response": raw_llm_response,
        "parsed_json":      parsed_json_str,
        "prompt_tokens":    prompt_tokens,
        "output_tokens":    output_tokens,
        "latency_ms":       latency_ms,
        "error_message":    error_message,
        "created_at":       now_utc,
    }

    try:
        client   = _get_client()
        table_id = _ensure_table(client)
        errors   = client.insert_rows_json(table_id, [row])
        if errors:
            logger.error("BigQuery insert errors: %s", errors)
        else:
            logger.info("BigQuery row inserted: parse_id=%s", parse_id)
    except Exception as exc:
        logger.error("BigQuery logging failed (non-fatal): %s", exc)

    return parse_id
