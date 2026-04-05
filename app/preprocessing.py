"""
Text extraction from supported file formats.

Supported formats:
  - .txt  → decoded as UTF-8 (fallback: latin-1)
  - .pdf  → extracted via PyMuPDF (fitz)

The functions intentionally return plain str so that the rest of the pipeline
can treat all formats identically.
"""
from __future__ import annotations

import io
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

# Max characters forwarded to the LLM to avoid blowing up the context window.
MAX_CHARS = 50_000


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def extract_text(file_bytes: bytes, filename: str) -> str:
    """
    Extract plain text from *file_bytes*.

    Parameters
    ----------
    file_bytes: Raw content of the uploaded file.
    filename:   Original filename (used to detect the extension).

    Returns
    -------
    str: Plain text, truncated to MAX_CHARS.

    Raises
    ------
    ValueError: If the file format is not supported.
    RuntimeError: If text extraction fails unexpectedly.
    """
    suffix = Path(filename).suffix.lower()

    if suffix == ".txt":
        text = _extract_txt(file_bytes)
    elif suffix == ".pdf":
        text = _extract_pdf(file_bytes)
    else:
        raise ValueError(
            f"Unsupported file format '{suffix}'. Accepted: .txt, .pdf"
        )

    if len(text) > MAX_CHARS:
        logger.warning(
            "Document '%s' truncated from %d to %d characters.",
            filename, len(text), MAX_CHARS,
        )
        text = text[:MAX_CHARS]

    return text.strip()


# ---------------------------------------------------------------------------
# Format-specific extractors
# ---------------------------------------------------------------------------

def _extract_txt(data: bytes) -> str:
    for encoding in ("utf-8", "latin-1", "cp1252"):
        try:
            return data.decode(encoding)
        except (UnicodeDecodeError, ValueError):
            continue
    raise RuntimeError("Could not decode TXT file with any supported encoding.")


def _extract_pdf(data: bytes) -> str:
    try:
        import fitz  # PyMuPDF
    except ImportError as exc:
        raise ImportError(
            "PyMuPDF is required for PDF extraction. "
            "Install it with: pip install pymupdf"
        ) from exc

    try:
        with fitz.open(stream=data, filetype="pdf") as doc:  # type: ignore[attr-defined]
            parts: list[str] = []
            for page in doc:
                parts.append(page.get_text("text"))
            return "\n".join(parts)
    except Exception as exc:
        raise RuntimeError(f"PDF extraction failed: {exc}") from exc
