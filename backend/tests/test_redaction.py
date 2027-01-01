"""Tests for secret redaction before logging, LLM prompts, and JIRA tickets."""

from app.core.redact import REDACTED, redact_secrets


def test_redacts_common_secret_patterns() -> None:
    raw = (
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.supersecret.sig\n"
        "password=my-db-pass api_key=sk-1234567890abcdefghijklmno\n"
        "url=postgresql://admin:hunter2@db.example.com/app\n"
        "aws=AKIAIOSFODNN7EXAMPLE\n"
        "contact=alice@example.com\n"
        "hex=0123456789abcdef0123456789abcdef"
    )
    out = redact_secrets(raw, extra_secrets=["my-custom-admin-token"])
    assert "supersecret" not in out
    assert "my-db-pass" not in out
    assert "hunter2" not in out
    assert "AKIAIOSFODNN7EXAMPLE" not in out
    assert "alice@example.com" not in out
    assert "0123456789abcdef0123456789abcdef" not in out
    assert REDACTED in out


def test_redacts_exact_configured_secrets() -> None:
    out = redact_secrets("leaked: super-secret-xyz", extra_secrets=["super-secret-xyz"])
    assert "super-secret-xyz" not in out
    assert REDACTED in out
