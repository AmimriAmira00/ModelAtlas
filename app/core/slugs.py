"""Deterministic slug generation used for unique natural keys."""

import re
import unicodedata


def slugify(value: str, max_length: int = 180) -> str:
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", normalized.lower()).strip("-")
    return slug[:max_length].rstrip("-") or "unknown"


def provider_slug(name: str) -> str:
    return slugify(name)


def model_slug(name: str, developer: str | None = None, model_family: str | None = None) -> str:
    parts = [part for part in (developer, model_family, name) if part]
    return slugify("-".join(parts), max_length=210)


def offering_slug(
    provider: str,
    model: str,
    version: str | None = None,
    deployment_type: str | None = None,
) -> str:
    parts = [part for part in (provider, model, version or "unversioned", deployment_type or "unspecified") if part]
    return slugify(":".join(parts), max_length=250)
