"""Secret / PII scanning. Findings never echo the matched value."""

from __future__ import annotations

import re

ALLOW_TOKEN = "kb-allow-secret"

# (name, severity, regex)
PATTERNS: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    ("aws-access-key", "error", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("private-key", "error", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("github-token", "error", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("slack-token", "error", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b")),
    ("anthropic-key", "error", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b")),
    ("jwt", "error", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")),
    (
        "credential-assignment",
        "error",
        re.compile(
            r"(?i)\b(?:api[_-]?key|secret|token|passw(?:or)?d|private[_-]?key)\b\s*[:=]\s*['\"]?"
            r"(?![<{$(])[A-Za-z0-9/+_\-.=]{16,}"
        ),
    ),
    ("email-address", "warning", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    (
        "private-ip",
        "warning",
        re.compile(r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b"),
    ),
)


def scan_text(text: str, *, pii: bool = True) -> list[tuple[int, str, str]]:
    """Return (line_no, pattern_name, severity); ``pii=False`` skips warning-level patterns."""
    findings: list[tuple[int, str, str]] = []
    for no, line in enumerate(text.splitlines(), 1):
        if ALLOW_TOKEN in line:
            continue
        for name, sev, rx in PATTERNS:
            if sev == "warning" and not pii:
                continue
            if rx.search(line):
                findings.append((no, name, sev))
    return findings
