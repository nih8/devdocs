"""Security helpers: PII redaction for query logs."""

from __future__ import annotations

import re

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(
    r"(?<!\w)(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{2,5}\)?[\s.-]?\d{3,5}(?:[\s.-]?\d{3,4})?)(?!\w)"
)
_KEY_RE = re.compile(
    r"\b(?:sk|gsk|pk|rk|ghp|xox[baprs])[-_][A-Za-z0-9_-]{12,}\b"
    r"|\bAKIA[0-9A-Z]{16}\b"
)


def redact_pii(text: str) -> str:
    """Redact emails, phone numbers, and key-like tokens from log text."""
    if not text:
        return text
    out = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    out = _KEY_RE.sub("[REDACTED_KEY]", out)
    out = _PHONE_RE.sub("[REDACTED_PHONE]", out)
    return out