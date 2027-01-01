"""Secret redaction utilities for logs, LLM prompts, and JIRA descriptions."""

from __future__ import annotations

import re
from collections.abc import Iterable

REDACTED = "[REDACTED]"

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # Authorization headers (Bearer / Basic)
    (re.compile(r"(?i)(authorization\s*[:=]\s*(?:bearer|basic)\s+)[^\s,;\"']+"), rf"\1{REDACTED}"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9\-._~+/]+=*"), rf"\1{REDACTED}"),
    # Key-value credentials
    (
        re.compile(
            r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|auth[_-]?token)"
            r"(\s*[:=]\s*[\"']?)([^\s,;\"'&}]+)"
        ),
        rf"\1\2{REDACTED}",
    ),
    # AWS access key IDs
    (re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), REDACTED),
    # Common provider tokens (GitHub, OpenAI/Groq/Slack/Atlassian-like)
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"), REDACTED),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"), REDACTED),
    (re.compile(r"\bgsk_[A-Za-z0-9]{20,}\b"), REDACTED),
    (re.compile(r"\bATATT[A-Za-z0-9_\-=]{20,}\b"), REDACTED),
    # URL embedded credentials scheme://user:pass@host
    (re.compile(r"(://[^:\s/]+:)([^@\s/]+)(@)"), rf"\1{REDACTED}\3"),
    # Long hex strings (32+ chars, typical API tokens/hashes)
    (re.compile(r"\b[0-9a-fA-F]{32,}\b"), REDACTED),
    # Private key blocks
    (
        re.compile(
            r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----",
            re.DOTALL,
        ),
        f"{REDACTED}_PRIVATE_KEY",
    ),
    # Email addresses (optional hygiene)
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[EMAIL_REDACTED]"),
)


def redact_secrets(text: str, extra_secrets: Iterable[str] = ()) -> str:
    """Scrub likely credentials and known secret values from arbitrary text."""
    if not text:
        return text
    result = text
    for secret in extra_secrets:
        if secret and len(secret) >= 4:
            result = result.replace(secret, REDACTED)
    for pattern, replacement in _PATTERNS:
        result = pattern.sub(replacement, result)
    return result
