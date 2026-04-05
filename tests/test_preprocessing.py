"""Unit tests for text extraction (no GCP credentials needed)."""
import pytest
from app.preprocessing import extract_text, MAX_CHARS


def test_extract_txt_utf8():
    text = "Hello, world! Invoice total: $100."
    result = extract_text(text.encode("utf-8"), "invoice.txt")
    assert result == text.strip()


def test_extract_txt_latin1():
    text = "Factura de José García por 500€."
    result = extract_text(text.encode("latin-1"), "factura.txt")
    assert "500" in result


def test_extract_txt_truncation():
    long_text = "a" * (MAX_CHARS + 1000)
    result = extract_text(long_text.encode("utf-8"), "long.txt")
    assert len(result) == MAX_CHARS


def test_unsupported_format():
    with pytest.raises(ValueError, match="Unsupported"):
        extract_text(b"data", "file.docx")
