from __future__ import annotations

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.auth.service import get_user_by_id
from app.core.enums import UserRole
from app.core.errors import APIError
from app.core.security import TokenError, decode_access_token
from app.db.models.user import User
from app.db.session import get_db


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise APIError(401, "unauthorized", "Authentication required.")
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = decode_access_token(token)
    except TokenError as exc:
        raise APIError(401, "unauthorized", str(exc)) from exc
    try:
        user_id = int(payload["sub"])
    except Exception as exc:
        raise APIError(401, "unauthorized", "Invalid token subject.") from exc
    user = get_user_by_id(db, user_id)
    if not user or not user.is_active or payload.get("version", 0) != user.session_version:
        raise APIError(401, "unauthorized", "User not found or inactive.")
    return user


def get_current_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != UserRole.ADMIN:
        raise APIError(403, "forbidden", "Administrator privileges required.")
    return user
