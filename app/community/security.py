"""Validation and abuse controls for user-published community text."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Type
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import APIError

SECRET_PATTERNS = (
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b", re.I),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"(?i)\b(?:api[_ -]?key|secret|password|token)\s*[:=]\s*['\"]?[A-Za-z0-9/+=._-]{12,}"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{20,}"),
    re.compile(r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?)://[^\s\"']+"),
)
HTML_TAG = re.compile(r"<[^>]*>")
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_text(value: str | None, *, required: bool = False) -> str | None:
    if value is None:
        return None
    if any(pattern.search(value) for pattern in SECRET_PATTERNS):
        raise APIError(400, "secret_detected", "Remove credentials or secret-like values before submitting community content.")
    cleaned = CONTROL_CHARS.sub("", HTML_TAG.sub("", value)).strip()
    if required and not cleaned:
        raise APIError(422, "empty_content", "Content must contain readable text.")
    return cleaned or None


def assert_no_secrets(value: object, *, label: str = "content") -> None:
    """Reject credential-like strings recursively without echoing the value."""
    if isinstance(value, str):
        if any(pattern.search(value) for pattern in SECRET_PATTERNS):
            raise APIError(400, "secret_detected", f"Remove credentials from {label} before saving or executing it.")
    elif isinstance(value, dict):
        for key, child in value.items():
            assert_no_secrets(str(key), label=label)
            assert_no_secrets(child, label=label)
    elif isinstance(value, (list, tuple)):
        for child in value:
            assert_no_secrets(child, label=label)


def validate_public_url(value: str | None) -> str | None:
    if value is None:
        return None
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise APIError(422, "invalid_source_url", "Source URL must be an http(s) URL without embedded credentials.")
    clean_text(value)
    return value


def validate_tags(tags: list[str]) -> list[str]:
    normalized: list[str] = []
    for tag in tags:
        value = clean_text(tag, required=True)
        value = re.sub(r"\s+", "-", value.lower() or "")
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", value):
            raise APIError(422, "invalid_tag", "Tags may contain only letters, numbers, hyphens and underscores.")
        if value not in normalized:
            normalized.append(value)
    return normalized


def enforce_rate_limit(db: Session, model: Type, owner_column, owner_id: int, *, limit: int, window_minutes: int, label: str) -> None:
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=window_minutes)
    count = db.scalar(
        select(func.count()).select_from(model).where(owner_column == owner_id, model.created_at >= cutoff)
    ) or 0
    if count >= limit:
        raise APIError(429, "rate_limited", f"Too many {label}; try again later.")
