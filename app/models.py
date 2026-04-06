"""
Pydantic models for the parsed document schema and BigQuery audit log.
"""
from __future__ import annotations

import json
from datetime import date
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Document payload
# ---------------------------------------------------------------------------

class DocType(str, Enum):
    invoice   = "invoice"
    ticket    = "ticket"
    receipt   = "receipt"
    contract  = "contract"
    other     = "other"


class LineItem(BaseModel):
    description: str = Field(..., description="Description of the product or service")
    quantity:    float = Field(..., gt=0, description="Quantity (must be > 0)")
    unit_price:  float = Field(..., ge=0, description="Unit price (must be >= 0)")


class DocumentData(BaseModel):
    issuer:       str       = Field(..., description="Entity that issued the document")
    issue_date:   date      = Field(..., description="Date the document was issued (YYYY-MM-DD)")
    total_amount: float     = Field(..., gt=0, description="Grand total (must be positive)")
    currency:     str       = Field(..., min_length=3, max_length=3, description="ISO 4217 currency code")
    line_items:   list[LineItem] = Field(default_factory=list, description="Line items in the document")
    doc_type:     DocType   = Field(..., description="Document category")

    @field_validator("currency")
    @classmethod
    def currency_uppercase(cls, v: str) -> str:
        return v.upper()

    def to_bq_dict(self) -> dict[str, Any]:
        """Return a BigQuery-friendly dict (dates as ISO strings)."""
        d = self.model_dump()
        d["issue_date"] = self.issue_date.isoformat()
        d["doc_type"]   = self.doc_type.value
        return d

    @classmethod
    def json_schema_for_llm(cls) -> dict[str, Any]:
        """Return a JSON Schema dict suitable for Gemini's response_schema."""
        schema = cls.model_json_schema()
        # Flatten $defs so Gemini can handle it without recursion issues
        inlined = _inline_refs(schema, schema.get("$defs", {}))
        # Vertex AI doesn't support exclusiveMinimum/exclusiveMaximum
        return _strip_unsupported(inlined)


# ---------------------------------------------------------------------------
# API response wrapper
# ---------------------------------------------------------------------------

class ParseResponse(BaseModel):
    status:          str             = "SUCCESS"
    parsed_data:     DocumentData | None = None
    error_message:   str | None      = None
    prompt_tokens:   int | None      = None
    output_tokens:   int | None      = None
    latency_ms:      float | None    = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _strip_unsupported(obj: Any) -> Any:
    """Remove JSON Schema fields not supported by Vertex AI."""
    unsupported = {"exclusiveMinimum", "exclusiveMaximum"}
    if isinstance(obj, dict):
        return {k: _strip_unsupported(v) for k, v in obj.items() if k not in unsupported}
    if isinstance(obj, list):
        return [_strip_unsupported(i) for i in obj]
    return obj


def _inline_refs(obj: Any, defs: dict) -> Any:
    """Recursively replace $ref pointers with their inline definition."""
    if isinstance(obj, dict):
        if "$ref" in obj:
            ref_name = obj["$ref"].split("/")[-1]
            return _inline_refs(defs.get(ref_name, obj), defs)
        return {k: _inline_refs(v, defs) for k, v in obj.items() if k != "$defs"}
    if isinstance(obj, list):
        return [_inline_refs(i, defs) for i in obj]
    return obj
