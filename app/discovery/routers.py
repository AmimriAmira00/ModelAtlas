from typing import Literal

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_admin, get_current_user
from app.core.errors import APIError
from app.db.models import AlertPreference, ChangeAlert, Observation, RefreshJob, User
from app.db.session import get_db
from app.discovery.collectors import SOURCES
from app.discovery.impact import mail_enabled
from app.discovery.index import clean, index
from app.discovery.refresh import review
from app.discovery.search import Query, search

router = APIRouter(prefix="/api/v1/discovery", tags=["discovery"])


def optional_user(authorization: str | None = Header(None), db: Session = Depends(get_db)):
    return get_current_user(authorization, db).id if authorization else None


@router.post("/search")
def find(payload: Query, owner=Depends(optional_user), db: Session = Depends(get_db)):
    return search(db, payload, owner)


@router.post("/ask")
def ask(payload: Query, owner=Depends(optional_user), db: Session = Depends(get_db)):
    return search(db, payload, owner, assistant=True)


class Preferences(BaseModel):
    in_app: bool
    email: bool = False


@router.put("/preferences")
def preferences(body: Preferences, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.email and not mail_enabled(user.email):
        raise APIError(422, "mail_disabled", "Secure email delivery is not configured for this account.")
    db.merge(AlertPreference(user_id=user.id, **body.model_dump()))
    db.commit()
    return body


@router.get("/alerts")
def inbox(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pref = db.get(AlertPreference, user.id)
    alerts = db.scalars(select(ChangeAlert).where(ChangeAlert.user_id == user.id, ChangeAlert.in_app.is_(True))
                        .order_by(ChangeAlert.id.desc()))
    return dict(in_app=bool(pref and pref.in_app), email=bool(pref and pref.email),
                email_available=mail_enabled(user.email),
                alerts=[dict(id=a.id, read=a.read, created_at=a.created_at, impact=a.impact) for a in alerts])


@router.patch("/alerts/{alert_id}")
def mark(alert_id: int, read: bool, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    alert = db.scalar(select(ChangeAlert).where(ChangeAlert.id == alert_id, ChangeAlert.user_id == user.id,
                                               ChangeAlert.in_app.is_(True)))
    if not alert:
        raise APIError(404, "not_found", "Notification not found.")
    alert.read = read
    db.commit()
    return {"read": read}


@router.post("/index")
def rebuild(full: bool = False, admin=Depends(get_current_admin), db: Session = Depends(get_db)):
    result = index(db, full)
    db.commit()
    return result


def safe(value):
    if isinstance(value, str):
        return clean(value)
    if isinstance(value, list):
        return [safe(v) for v in value]
    if isinstance(value, dict):
        return {k: safe(v) for k, v in value.items()}
    return value


@router.get("/reviews")
def queue(history: bool = False, before: int | None = None, admin=Depends(get_current_admin), db: Session = Depends(get_db)):
    stmt = select(Observation)
    if not history:
        stmt = stmt.where(Observation.status == "pending")
    if before:
        stmt = stmt.where(Observation.id < before)
    return dict(jobs=[dict(source=j.source, error=j.error, attempts=j.attempts, next_at=j.next_at,
                           checked_at=j.checked_at) for j in db.scalars(select(RefreshJob))],
                reviews=[dict(id=r.id, source=r.source, external_id=r.external_id, reason=r.reason,
                              date=r.observed_at, reviewed_at=r.reviewed_at, status=r.status,
                              url="https://" + "".join(SOURCES[r.source][:2]) if r.source in SOURCES else None,
                              previous=safe(r.previous), proposed=safe(r.proposed))
                         for r in db.scalars(stmt.order_by(Observation.id.desc()).limit(50))])


@router.post("/reviews/{event_id}")
def decide(event_id: int, action: Literal["accepted", "rejected", "resolved"],
           admin: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    review(db, event_id, admin.id, action)
    db.commit()
    return {"status": action}
