from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.schemas import AuthResponse, LoginRequest, RegisterRequest, UserOut
from app.core.enums import UserRole
from app.core.errors import APIError
from app.core.security import create_access_token, hash_password, verify_password
from app.db.models.user import User


def _user_out(user: User) -> UserOut:
    return UserOut.model_validate(user)


def register(session: Session, data: RegisterRequest) -> AuthResponse:
    existing = session.scalar(select(User).where(User.email == data.email))
    if existing:
        raise APIError(409, "conflict", "An account with this email already exists.")
    user = User(
        email=data.email,
        password_hash=hash_password(data.password),
        display_name=data.display_name,
        role=UserRole.USER,
        is_active=True,
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise APIError(409, "conflict", "Unable to register this account.") from None
    session.refresh(user)
    token = create_access_token(subject=user.id, role=user.role.value)
    return AuthResponse(access_token=token, user=_user_out(user))


def login(session: Session, data: LoginRequest) -> AuthResponse:
    user = session.scalar(select(User).where(User.email == data.email))
    if not user:
        hash_password(data.password)
        raise APIError(401, "unauthorized", "Invalid email or password.")
    if not verify_password(data.password, user.password_hash):
        raise APIError(401, "unauthorized", "Invalid email or password.")
    if not user.is_active:
        raise APIError(403, "forbidden", "This account is inactive.")
    if user.password_hash.startswith("pbkdf2_sha256$390000$"):
        user.password_hash = hash_password(data.password)
        session.commit()
    token = create_access_token(subject=user.id, role=user.role.value, version=user.session_version)
    return AuthResponse(access_token=token, user=_user_out(user))


def get_user_by_id(session: Session, user_id: int) -> User | None:
    return session.get(User, user_id)
