"""Password hashing and stateless signed access tokens (stdlib-only).

Trade-offs (documented for V2):
- PBKDF2-HMAC-SHA256 with a per-password random salt and 390k iterations is used
  because it is in the Python standard library and avoids extra dependencies.
  Argon2id/bcrypt are preferable when available; the hash format is versioned so
  a future migration can rehash on login.
- Access tokens are signed HMAC-SHA256 JSON envelopes (JWT-like) carrying
  `sub` (user id), `role`, `iat` and `exp`. They are stateless: revocation
  requires token expiry. A server-side session table can be added in a later
  version if immediate revocation is required.
- Secrets are read from the environment; no secret is logged or stored in code.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from app.core.config import get_settings

_PBKDF_ITERATIONS = 390_000
_ALG = "pbkdf2_sha256"


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF_ITERATIONS)
    return f"{_ALG}${_PBKDF_ITERATIONS}${_b64url_encode(salt)}${_b64url_encode(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        alg, iterations_s, salt_b64, digest_b64 = stored.split("$", 3)
        if alg != _ALG:
            return False
        iterations = int(iterations_s)
        salt = _b64url_decode(salt_b64)
        expected = _b64url_decode(digest_b64)
    except Exception:
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(candidate, expected)


def _signing_key() -> bytes:
    # Production must set SECRET_KEY. A per-environment fallback keeps local/dev usable.
    settings = get_settings()
    key = settings.secret_key or f"modelatlas-dev-{settings.environment}"
    return key.encode("utf-8")


def create_access_token(*, subject: int, role: str, expires_minutes: int | None = None) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=expires_minutes or settings.access_token_expire_minutes)
    payload = {
        "sub": str(subject),
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "type": "access",
    }
    payload_b = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(_signing_key(), payload_b.encode("ascii"), hashlib.sha256).digest()
    return f"{payload_b}.{_b64url_encode(sig)}"


class TokenError(ValueError):
    pass


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        payload_b, sig_b = token.split(".", 1)
    except ValueError as exc:
        raise TokenError("Malformed token") from exc
    expected = hmac.new(_signing_key(), payload_b.encode("ascii"), hashlib.sha256).digest()
    try:
        actual = _b64url_decode(sig_b)
    except Exception as exc:
        raise TokenError("Malformed token signature") from exc
    if not hmac.compare_digest(expected, actual):
        raise TokenError("Invalid token signature")
    try:
        payload = json.loads(_b64url_decode(payload_b))
    except Exception as exc:
        raise TokenError("Malformed token payload") from exc
    if payload.get("type") != "access":
        raise TokenError("Invalid token type")
    exp = int(payload.get("exp", 0))
    if datetime.now(timezone.utc).timestamp() > exp:
        raise TokenError("Token expired")
    return payload
