"""
PII sanitization utilities.

Masks emails and credit/debit card numbers before text is sent to the LLM,
reducing the risk of leaking sensitive data to an external model.
"""
from __future__ import annotations

import re

# ---------------------------------------------------------------------------
# Regex patterns
# ---------------------------------------------------------------------------

# Standard e-mail addresses
_EMAIL_RE = re.compile(
    r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}",
    re.IGNORECASE,
)

# Payment card numbers: 13–19 digits, optionally separated by spaces or hyphens.
# Covers Visa (13/16), MC (16), Amex (15), Discover (16), UnionPay (16–19).
_CARD_RE = re.compile(
    r"\b(?:\d[ \-]?){13,19}\b"
)

# Social Security / DNI-style patterns (Argentina CBU: 22 digits)
_CBU_RE = re.compile(r"\b\d{22}\b")

# Argentine CUIL/CUIT: XX-XXXXXXXX-X
_CUIL_RE = re.compile(r"\b\d{2}-\d{8}-\d\b")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def sanitize_text(text: str) -> tuple[str, list[str]]:
    """
    Mask PII in *text* and return (sanitized_text, list_of_redacted_items).

    Redacted tokens are replaced with a type label, e.g. ``[EMAIL]``,
    ``[CARD_NUMBER]``, ``[CBU]``, ``[CUIL]``.
    """
    redacted: list[str] = []
    sanitized = text

    sanitized, found = _redact(sanitized, _EMAIL_RE, "[EMAIL]")
    redacted.extend(found)

    sanitized, found = _redact(sanitized, _CARD_RE, "[CARD_NUMBER]")
    redacted.extend(found)

    sanitized, found = _redact(sanitized, _CBU_RE, "[CBU]")
    redacted.extend(found)

    sanitized, found = _redact(sanitized, _CUIL_RE, "[CUIL]")
    redacted.extend(found)

    return sanitized, redacted


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _redact(text: str, pattern: re.Pattern, label: str) -> tuple[str, list[str]]:
    found: list[str] = []

    def replacer(m: re.Match) -> str:
        found.append(m.group())
        return label

    return pattern.sub(replacer, text), found
