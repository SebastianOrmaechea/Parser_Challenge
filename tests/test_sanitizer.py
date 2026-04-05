"""Unit tests for the PII sanitizer (no GCP credentials needed)."""
import pytest
from app.sanitizer import sanitize_text


def test_email_masked():
    text = "Contact us at user@example.com for help."
    result, found = sanitize_text(text)
    assert "[EMAIL]" in result
    assert "user@example.com" not in result
    assert "user@example.com" in found


def test_card_masked():
    text = "Card number: 4111 1111 1111 1111 was charged."
    result, found = sanitize_text(text)
    assert "[CARD_NUMBER]" in result
    assert "4111" not in result


def test_cuil_masked():
    text = "CUIT del emisor: 30-12345678-9"
    result, found = sanitize_text(text)
    assert "[CUIL]" in result
    assert "30-12345678-9" not in result


def test_no_pii():
    text = "Invoice #001 from Acme Corp. Total: $500 USD."
    result, found = sanitize_text(text)
    assert result == text
    assert found == []


def test_multiple_pii_types():
    text = "Email: a@b.com, card: 1234-5678-9012-3456, CUIT: 20-98765432-1"
    result, found = sanitize_text(text)
    assert len(found) == 3
    assert "a@b.com" not in result
