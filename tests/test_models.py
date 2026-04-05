"""Unit tests for Pydantic models."""
import pytest
from datetime import date
from pydantic import ValidationError
from app.models import DocumentData, LineItem


VALID_DOC = {
    "issuer": "Acme Corp",
    "issue_date": "2024-01-15",
    "total_amount": 1500.0,
    "currency": "usd",       # lowercase → should be normalised
    "line_items": [{"description": "Widget", "quantity": 2, "unit_price": 750.0}],
    "doc_type": "invoice",
}


def test_valid_document():
    doc = DocumentData.model_validate(VALID_DOC)
    assert doc.currency == "USD"
    assert doc.total_amount == 1500.0
    assert len(doc.line_items) == 1


def test_total_amount_must_be_positive():
    bad = {**VALID_DOC, "total_amount": -10.0}
    with pytest.raises(ValidationError):
        DocumentData.model_validate(bad)


def test_currency_must_be_3_chars():
    bad = {**VALID_DOC, "currency": "US"}
    with pytest.raises(ValidationError):
        DocumentData.model_validate(bad)


def test_line_item_quantity_positive():
    bad_item = {"description": "x", "quantity": 0, "unit_price": 10.0}
    with pytest.raises(ValidationError):
        LineItem.model_validate(bad_item)


def test_json_schema_for_llm_has_no_defs():
    schema = DocumentData.json_schema_for_llm()
    assert "$defs" not in schema
    assert "properties" in schema
