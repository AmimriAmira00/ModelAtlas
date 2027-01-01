from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.core.errors import APIError
from app.db.models.user import User
from app.db.models.workspace import (
    ApiConfiguration,
    Bookmark,
    Collection,
    CollectionItem,
    Note,
    OfferingTag,
    UserTag,
)
from app.db.models.offering import Offering
from app.db.session import get_db
from app.workspace.schemas import (
    ApiConfigCreate,
    ApiConfigOut,
    ApiConfigUpdate,
    BookmarkCreate,
    BookmarkOut,
    CollectionCreate,
    CollectionDetailOut,
    CollectionItemCreate,
    CollectionItemOut,
    CollectionOut,
    CollectionUpdate,
    NoteCreate,
    NoteOut,
    NoteUpdate,
    OfferingTagCreate,
    OfferingTagOut,
    TagCreate,
    TagOut,
)

router = APIRouter(prefix="/api/v1/workspace", tags=["workspace"])


def _owned(session: Session, model, obj_id: int, user_id: int, label: str):
    obj = session.get(model, obj_id)
    if not obj or getattr(obj, "user_id", None) != user_id:
        raise APIError(404, "not_found", f"{label} not found.")
    return obj


def _require_offering(session: Session, offering_id: int) -> Offering:
    offering = session.get(Offering, offering_id)
    if not offering:
        raise APIError(404, "not_found", "Offering not found.")
    return offering


# Collections
@router.get("/collections", response_model=list[CollectionOut])
def list_collections(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Collection).where(Collection.user_id == user.id).order_by(Collection.created_at.desc())).all()
    out = []
    for c in rows:
        count = db.scalar(select(func.count()).select_from(CollectionItem).where(CollectionItem.collection_id == c.id)) or 0
        out.append(CollectionOut(id=c.id, name=c.name, description=c.description, created_at=c.created_at, updated_at=c.updated_at, item_count=count))
    return out


@router.post("/collections", response_model=CollectionOut, status_code=201)
def create_collection(payload: CollectionCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    name = payload.name.strip()
    existing = db.scalar(select(Collection).where(Collection.user_id == user.id, Collection.name == name))
    if existing:
        raise APIError(409, "conflict", "A collection with this name already exists.")
    c = Collection(user_id=user.id, name=name, description=payload.description)
    db.add(c)
    db.commit()
    db.refresh(c)
    return CollectionOut(id=c.id, name=c.name, description=c.description, created_at=c.created_at, updated_at=c.updated_at, item_count=0)


@router.get("/collections/{collection_id}", response_model=CollectionDetailOut)
def get_collection(collection_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _owned(db, Collection, collection_id, user.id, "Collection")
    items = db.scalars(select(CollectionItem).where(CollectionItem.collection_id == c.id).order_by(CollectionItem.created_at.desc())).all()
    return CollectionDetailOut(
        id=c.id, name=c.name, description=c.description, created_at=c.created_at, updated_at=c.updated_at,
        item_count=len(items), items=[CollectionItemOut.model_validate(i) for i in items],
    )


@router.patch("/collections/{collection_id}", response_model=CollectionOut)
def update_collection(collection_id: int, payload: CollectionUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _owned(db, Collection, collection_id, user.id, "Collection")
    if payload.name is not None:
        name = payload.name.strip()
        existing = db.scalar(select(Collection).where(Collection.user_id == user.id, Collection.name == name, Collection.id != c.id))
        if existing:
            raise APIError(409, "conflict", "A collection with this name already exists.")
        c.name = name
    if payload.description is not None:
        c.description = payload.description
    db.add(c)
    db.commit()
    db.refresh(c)
    count = db.scalar(select(func.count()).select_from(CollectionItem).where(CollectionItem.collection_id == c.id)) or 0
    return CollectionOut(id=c.id, name=c.name, description=c.description, created_at=c.created_at, updated_at=c.updated_at, item_count=count)


@router.delete("/collections/{collection_id}", status_code=204)
def delete_collection(collection_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _owned(db, Collection, collection_id, user.id, "Collection")
    db.delete(c)
    db.commit()
    return None


@router.post("/collections/{collection_id}/items", response_model=CollectionItemOut, status_code=201)
def add_collection_item(collection_id: int, payload: CollectionItemCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _owned(db, Collection, collection_id, user.id, "Collection")
    _require_offering(db, payload.offering_id)
    existing = db.scalar(select(CollectionItem).where(CollectionItem.collection_id == c.id, CollectionItem.offering_id == payload.offering_id))
    if existing:
        return CollectionItemOut.model_validate(existing)
    item = CollectionItem(collection_id=c.id, offering_id=payload.offering_id)
    db.add(item)
    db.commit()
    db.refresh(item)
    return CollectionItemOut.model_validate(item)


@router.delete("/collections/{collection_id}/items/{offering_id}", status_code=204)
def remove_collection_item(collection_id: int, offering_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _owned(db, Collection, collection_id, user.id, "Collection")
    item = db.scalar(select(CollectionItem).where(CollectionItem.collection_id == c.id, CollectionItem.offering_id == offering_id))
    if not item:
        raise APIError(404, "not_found", "Collection item not found.")
    db.delete(item)
    db.commit()
    return None


# Bookmarks
@router.get("/bookmarks", response_model=list[BookmarkOut])
def list_bookmarks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Bookmark).where(Bookmark.user_id == user.id).order_by(Bookmark.created_at.desc())).all()
    return [BookmarkOut.model_validate(r) for r in rows]


@router.post("/bookmarks", response_model=BookmarkOut, status_code=201)
def add_bookmark(payload: BookmarkCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_offering(db, payload.offering_id)
    existing = db.scalar(select(Bookmark).where(Bookmark.user_id == user.id, Bookmark.offering_id == payload.offering_id))
    if existing:
        return BookmarkOut.model_validate(existing)
    b = Bookmark(user_id=user.id, offering_id=payload.offering_id)
    db.add(b)
    db.commit()
    db.refresh(b)
    return BookmarkOut.model_validate(b)


@router.delete("/bookmarks/{offering_id}", status_code=204)
def remove_bookmark(offering_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    b = db.scalar(select(Bookmark).where(Bookmark.user_id == user.id, Bookmark.offering_id == offering_id))
    if not b:
        raise APIError(404, "not_found", "Bookmark not found.")
    db.delete(b)
    db.commit()
    return None


# Notes
@router.get("/notes", response_model=list[NoteOut])
def list_notes(offering_id: int | None = Query(default=None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Note).where(Note.user_id == user.id)
    if offering_id is not None:
        stmt = stmt.where(Note.offering_id == offering_id)
    rows = db.scalars(stmt.order_by(Note.updated_at.desc())).all()
    return [NoteOut.model_validate(r) for r in rows]


@router.post("/notes", response_model=NoteOut, status_code=201)
def create_note(payload: NoteCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if payload.offering_id is not None:
        _require_offering(db, payload.offering_id)
    n = Note(user_id=user.id, offering_id=payload.offering_id, title=payload.title.strip(), body=payload.body)
    db.add(n)
    db.commit()
    db.refresh(n)
    return NoteOut.model_validate(n)


@router.patch("/notes/{note_id}", response_model=NoteOut)
def update_note(note_id: int, payload: NoteUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = _owned(db, Note, note_id, user.id, "Note")
    if payload.title is not None:
        n.title = payload.title.strip()
    if payload.body is not None:
        n.body = payload.body
    db.add(n)
    db.commit()
    db.refresh(n)
    return NoteOut.model_validate(n)


@router.delete("/notes/{note_id}", status_code=204)
def delete_note(note_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = _owned(db, Note, note_id, user.id, "Note")
    db.delete(n)
    db.commit()
    return None


# Tags
@router.get("/tags", response_model=list[TagOut])
def list_tags(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(UserTag).where(UserTag.user_id == user.id).order_by(UserTag.name.asc())).all()
    return [TagOut.model_validate(r) for r in rows]


@router.post("/tags", response_model=TagOut, status_code=201)
def create_tag(payload: TagCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    name = payload.name.strip().lower()
    existing = db.scalar(select(UserTag).where(UserTag.user_id == user.id, UserTag.name == name))
    if existing:
        return TagOut.model_validate(existing)
    t = UserTag(user_id=user.id, name=name)
    db.add(t)
    db.commit()
    db.refresh(t)
    return TagOut.model_validate(t)


@router.delete("/tags/{tag_id}", status_code=204)
def delete_tag(tag_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    t = _owned(db, UserTag, tag_id, user.id, "Tag")
    db.delete(t)
    db.commit()
    return None


@router.get("/offering-tags", response_model=list[OfferingTagOut])
def list_offering_tags(offering_id: int | None = Query(default=None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(OfferingTag, UserTag.name).join(UserTag, UserTag.id == OfferingTag.tag_id).where(OfferingTag.user_id == user.id)
    if offering_id is not None:
        stmt = stmt.where(OfferingTag.offering_id == offering_id)
    rows = db.execute(stmt.order_by(UserTag.name.asc())).all()
    return [OfferingTagOut(id=ot.id, offering_id=ot.offering_id, tag_id=ot.tag_id, tag_name=name) for ot, name in rows]


@router.post("/offering-tags", response_model=OfferingTagOut, status_code=201)
def add_offering_tag(payload: OfferingTagCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_offering(db, payload.offering_id)
    tag = _owned(db, UserTag, payload.tag_id, user.id, "Tag")
    existing = db.scalar(select(OfferingTag).where(OfferingTag.user_id == user.id, OfferingTag.offering_id == payload.offering_id, OfferingTag.tag_id == payload.tag_id))
    if existing:
        return OfferingTagOut(id=existing.id, offering_id=existing.offering_id, tag_id=existing.tag_id, tag_name=tag.name)
    ot = OfferingTag(user_id=user.id, offering_id=payload.offering_id, tag_id=payload.tag_id)
    db.add(ot)
    db.commit()
    db.refresh(ot)
    return OfferingTagOut(id=ot.id, offering_id=ot.offering_id, tag_id=ot.tag_id, tag_name=tag.name)


@router.delete("/offering-tags/{offering_tag_id}", status_code=204)
def remove_offering_tag(offering_tag_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ot = _owned(db, OfferingTag, offering_tag_id, user.id, "Offering tag")
    db.delete(ot)
    db.commit()
    return None


# Saved searches by simple query over saved items (bookmarks + collection items)
@router.get("/saved-offerings")
def search_saved_offerings(q: str | None = Query(default=None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Return offering IDs saved by the user, optionally filtered by q against offering/model/provider names.
    from app.db.models.model import Model
    from app.db.models.provider import Provider

    saved_ids = set(db.scalars(select(Bookmark.offering_id).where(Bookmark.user_id == user.id)).all())
    saved_ids.update(db.scalars(select(CollectionItem.offering_id).join(Collection, Collection.id == CollectionItem.collection_id).where(Collection.user_id == user.id)).all())
    if not saved_ids:
        return {"items": [], "total": 0}
    stmt = select(Offering, Model, Provider).join(Model, Model.id == Offering.model_id).join(Provider, Provider.id == Offering.provider_id).where(Offering.id.in_(saved_ids))
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(func.lower(Model.name).like(like) | func.lower(Provider.name).like(like) | func.lower(func.coalesce(Offering.model_version, "")).like(like))
    rows = db.execute(stmt.order_by(Model.name.asc())).all()
    items = []
    for offering, model, provider in rows:
        items.append({
            "offering_id": offering.id,
            "model_name": model.name,
            "provider_name": provider.name,
            "model_version": offering.model_version,
            "deployment_type": offering.deployment_type.value if offering.deployment_type else None,
            "bookmarked": offering.id in set(db.scalars(select(Bookmark.offering_id).where(Bookmark.user_id == user.id)).all()),
        })
    # dedupe by offering_id
    seen = set()
    deduped = []
    for it in items:
        if it["offering_id"] in seen:
            continue
        seen.add(it["offering_id"])
        deduped.append(it)
    return {"items": deduped, "total": len(deduped)}


# API configurations (non-secret metadata only)
def validate_config(payload: ApiConfigCreate) -> None:
    import re
    from urllib.parse import urlsplit

    from app.community.security import assert_no_secrets

    assert_no_secrets(payload.model_dump(), label="API configuration")
    if payload.env_var_name and not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*", payload.env_var_name):
        raise APIError(422, "invalid_name", "Provide an environment variable name only.")
    for value in (payload.endpoint, payload.documentation_url):
        if not value:
            continue
        try:
            parsed = urlsplit(value)
            if (parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username is not None
                    or parsed.password is not None or parsed.query or "\\" in value):
                raise ValueError
        except ValueError:
            raise APIError(422, "invalid_url", "Use HTTP(S) URLs without credentials or query parameters.") from None


@router.get("/api-configs", response_model=list[ApiConfigOut])
def list_api_configs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ApiConfiguration).where(ApiConfiguration.user_id == user.id).order_by(ApiConfiguration.created_at.desc())).all()
    return [ApiConfigOut.model_validate(r) for r in rows]


@router.post("/api-configs", response_model=ApiConfigOut, status_code=201)
def create_api_config(payload: ApiConfigCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    validate_config(payload)
    c = ApiConfiguration(user_id=user.id, **payload.model_dump())
    db.add(c)
    db.commit()
    db.refresh(c)
    return ApiConfigOut.model_validate(c)


@router.patch("/api-configs/{config_id}", response_model=ApiConfigOut)
def update_api_config(config_id: int, payload: ApiConfigUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    validate_config(payload)
    c = _owned(db, ApiConfiguration, config_id, user.id, "API configuration")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(c, k, v)
    db.add(c)
    db.commit()
    db.refresh(c)
    return ApiConfigOut.model_validate(c)


@router.delete("/api-configs/{config_id}", status_code=204)
def delete_api_config(config_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    c = _owned(db, ApiConfiguration, config_id, user.id, "API configuration")
    db.delete(c)
    db.commit()
    return None
