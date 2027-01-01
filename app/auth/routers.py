from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.auth import service
from app.auth.deps import get_current_user
from app.auth.schemas import AuthResponse, LoginRequest, RegisterRequest, UpdateProfileRequest, UserOut
from app.db.models.user import User
from app.db.session import get_db

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/register", response_model=AuthResponse, status_code=201)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> AuthResponse:
    return service.register(db, payload)


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    return service.login(db, payload)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(user)


@router.patch("/me", response_model=UserOut)
def update_me(payload: UpdateProfileRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> UserOut:
    if payload.display_name is not None:
        user.display_name = payload.display_name.strip() or None
    db.add(user)
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)


@router.post("/logout")
def logout(_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, bool]:
    db.execute(update(User).where(User.id == _user.id).values(session_version=User.session_version + 1))
    db.commit()
    return {"logged_out": True}
