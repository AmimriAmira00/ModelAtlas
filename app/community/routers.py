"""Public community discovery, authenticated contributions and admin moderation."""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_admin, get_current_user
from app.core.enums import (
    CommunityStatus, CommunityVerification, ContributionKind, ReportStatus,
    ReviewTargetType,
)
from app.core.errors import APIError
from app.db.models import (
    Category, Collection, CollectionContribution, CollectionItem,
    CollectionPublication, CollectionPublicationItem, CommunityComment,
    CommunityReview, Contribution, ContributionReport, ContributionRevision,
    ContributionVote, Model, ModerationAction, Offering, Provider, ReviewHelpful,
    User,
)
from app.db.session import get_db
from app.community.schemas import (
    CommentInput, CommentOut, ContributionInput, ContributionOut, ModerationInput,
    PublishCollectionInput, PublicCollectionOut, ReportDecisionInput,
    ReportInput, ReviewInput, ReviewOut, RevisionOut, VoteInput,
)
from app.community.security import clean_text, enforce_rate_limit, validate_public_url, validate_tags

router = APIRouter(prefix="/api/v1", tags=["community"])


def _target_name(db: Session, model, object_id: int | None) -> str | None:
    row = db.get(model, object_id) if object_id is not None else None
    return getattr(row, "name", None) if row else None


def _allowed_contribution(db: Session, contribution_id: int, user: User | None = None) -> Contribution:
    item = db.get(Contribution, contribution_id)
    if not item or (
        item.status != CommunityStatus.APPROVED
        and not (user and (user.id == item.owner_id or user.role.value == "admin"))
    ):
        raise APIError(404, "not_found", "Community contribution not found.")
    return item


def _contribution_out(db: Session, item: Contribution) -> dict[str, Any]:
    up = db.scalar(select(func.count()).select_from(ContributionVote).where(
        ContributionVote.contribution_id == item.id, ContributionVote.value == 1
    )) or 0
    down = db.scalar(select(func.count()).select_from(ContributionVote).where(
        ContributionVote.contribution_id == item.id, ContributionVote.value == -1
    )) or 0
    comments = db.scalar(select(func.count()).select_from(CommunityComment).where(
        CommunityComment.contribution_id == item.id, CommunityComment.removed_at.is_(None)
    )) or 0
    offering = db.get(Offering, item.offering_id) if item.offering_id else None
    return {
        "id": item.id, "owner_id": item.owner_id, "kind": item.kind, "status": item.status,
        "verification_status": item.verification_status, "title": item.title,
        "description": item.description, "provider_id": item.provider_id,
        "provider_name": _target_name(db, Provider, item.provider_id), "model_id": item.model_id,
        "model_name": _target_name(db, Model, item.model_id), "offering_id": item.offering_id,
        "deployment_type": offering.deployment_type.value if offering and offering.deployment_type else None,
        "official_source_url": item.official_source_url, "category_slugs": item.category_slugs_json or [],
        "tags": item.tags_json or [], "integration_instructions": item.integration_instructions,
        "observed_limitations": item.observed_limitations, "observed_at": item.observed_at,
        "correction_field": item.correction_field, "proposed_correction": item.proposed_correction,
        "created_at": item.created_at, "updated_at": item.updated_at, "published_at": item.published_at,
        "upvotes": up, "downvotes": down, "score": up - down, "comment_count": comments,
        "popularity_note": "Popularity reflects community activity, not model quality.",
        "fact_status_note": "Community-submitted experience; not a verified provider fact.",
    }


def _snapshot(item: Contribution) -> dict[str, Any]:
    return {
        "kind": item.kind.value, "title": item.title, "description": item.description,
        "provider_id": item.provider_id, "model_id": item.model_id, "offering_id": item.offering_id,
        "official_source_url": item.official_source_url, "category_slugs": item.category_slugs_json or [],
        "tags": item.tags_json or [], "integration_instructions": item.integration_instructions,
        "observed_limitations": item.observed_limitations,
        "observed_at": item.observed_at.isoformat() if item.observed_at else None,
        "correction_field": item.correction_field, "proposed_correction": item.proposed_correction,
    }


def _clean_input(db: Session, payload: ContributionInput) -> dict[str, Any]:
    data = payload.model_dump()
    data.pop("revision_reason", None)
    data["title"] = clean_text(data["title"], required=True)
    data["description"] = clean_text(data["description"], required=True)
    data["integration_instructions"] = clean_text(data["integration_instructions"])
    data["observed_limitations"] = clean_text(data["observed_limitations"])
    data["proposed_correction"] = clean_text(data["proposed_correction"])
    data["correction_field"] = clean_text(data["correction_field"])
    data["official_source_url"] = validate_public_url(
        str(data["official_source_url"]) if data["official_source_url"] else None
    )
    data["tags"] = validate_tags(data["tags"])
    data["category_slugs"] = list(dict.fromkeys(
        clean_text(v, required=True).lower() for v in data["category_slugs"]
    ))
    if data["category_slugs"]:
        known = set(db.scalars(select(Category.slug).where(Category.slug.in_(data["category_slugs"]))).all())
        if known != set(data["category_slugs"]):
            raise APIError(422, "invalid_category", "One or more category slugs do not exist in the catalog.")
    offering = db.get(Offering, data["offering_id"]) if data["offering_id"] else None
    provider = db.get(Provider, data["provider_id"]) if data["provider_id"] else None
    model = db.get(Model, data["model_id"]) if data["model_id"] else None
    if data["offering_id"] and not offering:
        raise APIError(404, "not_found", "Offering not found.")
    if data["provider_id"] and not provider:
        raise APIError(404, "not_found", "Provider not found.")
    if data["model_id"] and not model:
        raise APIError(404, "not_found", "Model not found.")
    if offering and (data["provider_id"] not in (None, offering.provider_id) or data["model_id"] not in (None, offering.model_id)):
        raise APIError(422, "catalog_mismatch", "Offering must match the associated provider and model.")
    if offering:
        data["provider_id"], data["model_id"] = offering.provider_id, offering.model_id
    return data


def _apply(item: Contribution, data: dict[str, Any]) -> None:
    for key, value in data.items():
        if key in {
            "kind", "title", "description", "provider_id", "model_id", "offering_id",
            "official_source_url", "integration_instructions", "observed_limitations",
            "observed_at", "correction_field", "proposed_correction",
        }:
            setattr(item, key, value)
    item.category_slugs_json = data["category_slugs"]
    item.tags_json = data["tags"]


def _require_approved_review(db: Session, review_id: int) -> CommunityReview:
    item = db.get(CommunityReview, review_id)
    if not item or item.status != CommunityStatus.APPROVED:
        raise APIError(404, "not_found", "Community review not found.")
    return item


def _collection_public_out(db: Session, publication: CollectionPublication) -> dict[str, Any]:
    item_rows = db.execute(
        select(Offering, Provider.name, Model.name)
        .join(Provider, Offering.provider_id == Provider.id)
        .join(Model, Offering.model_id == Model.id)
        .join(CollectionPublicationItem, CollectionPublicationItem.offering_id == Offering.id)
        .where(CollectionPublicationItem.publication_id == publication.id)
        .order_by(Offering.id)
    ).all()
    offerings = [{
        "offering_id": off.id, "offering_slug": off.slug, "provider_id": off.provider_id,
        "provider_name": provider_name, "model_id": off.model_id, "model_name": model_name,
        "deployment_type": off.deployment_type.value if off.deployment_type else None,
        "model_version": off.model_version,
    } for off, provider_name, model_name in item_rows]
    return {
        "id": publication.id, "owner_id": publication.owner_id, "title": publication.title,
        "public_description": publication.public_description, "published_at": publication.published_at,
        "offerings": offerings,
    }


@router.get("/community/contributions", response_model=dict)
def search_contributions(
    q: Optional[str] = Query(default=None, max_length=160),
    kind: Optional[ContributionKind] = None,
    provider_id: Optional[int] = Query(default=None, ge=1),
    model_id: Optional[int] = Query(default=None, ge=1),
    capability: Optional[str] = Query(default=None, max_length=80),
    category: Optional[str] = Query(default=None, max_length=80),
    deployment_type: Optional[str] = Query(default=None, max_length=40),
    tag: Optional[str] = Query(default=None, max_length=40),
    published_after: Optional[date] = None,
    published_before: Optional[date] = None,
    popularity: bool = False,
    verification_status: Optional[CommunityVerification] = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = select(Contribution).where(Contribution.status == CommunityStatus.APPROVED)
    if q:
        term = f"%{q.strip()}%"
        query = query.where(or_(
            Contribution.title.ilike(term), Contribution.description.ilike(term),
            cast(Contribution.tags_json, String).ilike(term),
        ))
    if kind:
        query = query.where(Contribution.kind == kind)
    if provider_id:
        query = query.where(Contribution.provider_id == provider_id)
    if model_id:
        query = query.where(Contribution.model_id == model_id)
    if capability:
        query = query.where(cast(Model.capabilities, String).ilike(f"%{capability}%")).join(
            Model, Contribution.model_id == Model.id
        )
    if category:
        query = query.where(cast(Contribution.category_slugs_json, String).ilike(f'%"{category}"%'))
    if deployment_type:
        query = query.join(Offering, Contribution.offering_id == Offering.id).where(
            Offering.deployment_type == deployment_type
        )
    if tag:
        query = query.where(cast(Contribution.tags_json, String).ilike(f'%"{tag.lower()}"%'))
    if published_after:
        query = query.where(Contribution.published_at >= datetime.combine(published_after, datetime.min.time(), timezone.utc))
    if published_before:
        query = query.where(Contribution.published_at < datetime.combine(published_before, datetime.max.time(), timezone.utc))
    if verification_status:
        query = query.where(Contribution.verification_status == verification_status)

    items = db.scalars(query).unique().all()
    output = [_contribution_out(db, item) for item in items]
    if popularity:
        output.sort(key=lambda row: (row["score"], row["upvotes"] + row["downvotes"], row["id"]), reverse=True)
    else:
        output.sort(key=lambda row: (row["published_at"] or row["created_at"], row["id"]), reverse=True)
    total = len(output)
    start = (page - 1) * page_size
    return {"items": output[start:start + page_size], "total": total, "page": page, "page_size": page_size}


@router.get("/community/contributions/{contribution_id}", response_model=ContributionOut)
def get_contribution(contribution_id: int, db: Session = Depends(get_db)):
    item = _allowed_contribution(db, contribution_id)
    return _contribution_out(db, item)


@router.get("/community/mine", response_model=list[ContributionOut])
def my_contributions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Contribution).where(Contribution.owner_id == user.id).order_by(Contribution.updated_at.desc())).all()
    return [_contribution_out(db, row) for row in rows]


@router.post("/community/contributions", response_model=ContributionOut, status_code=201)
def create_contribution(payload: ContributionInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    enforce_rate_limit(db, Contribution, Contribution.owner_id, user.id, limit=5, window_minutes=60, label="contributions")
    data = _clean_input(db, payload)
    duplicate = db.scalar(select(Contribution.id).where(
        Contribution.owner_id == user.id, func.lower(Contribution.title) == data["title"].lower(),
        Contribution.status != CommunityStatus.REMOVED,
    ))
    if duplicate:
        raise APIError(409, "duplicate_submission", "You already submitted a contribution with this title.")
    item = Contribution(owner_id=user.id, status=CommunityStatus.PENDING, verification_status=(
        CommunityVerification.SOURCE_LINKED if data["official_source_url"] else CommunityVerification.UNVERIFIED
    ))
    _apply(item, data)
    db.add(item)
    db.flush()
    db.add(ContributionRevision(
        contribution_id=item.id, editor_id=user.id, revision_number=1,
        snapshot_json=_snapshot(item), reason="Initial submission",
    ))
    db.commit()
    db.refresh(item)
    return _contribution_out(db, item)


@router.patch("/community/contributions/{contribution_id}", response_model=ContributionOut)
def update_contribution(contribution_id: int, payload: ContributionInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = db.get(Contribution, contribution_id)
    if not item or item.owner_id != user.id:
        raise APIError(404, "not_found", "Community contribution not found.")
    if item.status == CommunityStatus.REMOVED:
        raise APIError(409, "removed", "Removed contributions cannot be edited.")
    data = _clean_input(db, payload)
    latest = db.scalar(select(func.max(ContributionRevision.revision_number)).where(
        ContributionRevision.contribution_id == item.id
    )) or 0
    _apply(item, data)
    item.status = CommunityStatus.PENDING
    item.published_at = None
    item.verification_status = CommunityVerification.SOURCE_LINKED if data["official_source_url"] else CommunityVerification.UNVERIFIED
    db.add(ContributionRevision(
        contribution_id=item.id, editor_id=user.id, revision_number=latest + 1,
        snapshot_json=_snapshot(item), reason=clean_text(payload.revision_reason) or "Owner edit; re-review required",
    ))
    db.commit()
    db.refresh(item)
    return _contribution_out(db, item)


@router.delete("/community/contributions/{contribution_id}", status_code=204)
def delete_contribution(contribution_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = db.get(Contribution, contribution_id)
    if not item or item.owner_id != user.id:
        raise APIError(404, "not_found", "Community contribution not found.")
    latest = db.scalar(select(func.max(ContributionRevision.revision_number)).where(
        ContributionRevision.contribution_id == item.id
    )) or 0
    db.add(ContributionRevision(
        contribution_id=item.id, editor_id=user.id, revision_number=latest + 1,
        snapshot_json=_snapshot(item), reason="Owner removed contribution",
    ))
    item.status = CommunityStatus.REMOVED
    item.published_at = None
    db.commit()
    return Response(status_code=204)


@router.get("/community/contributions/{contribution_id}/revisions", response_model=list[RevisionOut])
def contribution_revisions(contribution_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = db.get(Contribution, contribution_id)
    if not item or (item.status != CommunityStatus.APPROVED and item.owner_id != user.id and user.role.value != "admin"):
        raise APIError(404, "not_found", "Community contribution not found.")
    rows = db.scalars(select(ContributionRevision).where(
        ContributionRevision.contribution_id == contribution_id
    ).order_by(ContributionRevision.revision_number.desc())).all()
    return [{"revision_number": r.revision_number, "editor_id": r.editor_id, "snapshot": r.snapshot_json, "reason": r.reason, "created_at": r.created_at} for r in rows]


@router.post("/community/contributions/{contribution_id}/vote")
def vote_contribution(contribution_id: int, payload: VoteInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = _allowed_contribution(db, contribution_id)
    if item.owner_id == user.id:
        raise APIError(409, "self_vote", "You cannot vote on your own contribution.")
    current = db.scalar(select(ContributionVote).where(
        ContributionVote.contribution_id == contribution_id, ContributionVote.user_id == user.id
    ))
    if current:
        current.value = payload.value
    else:
        db.add(ContributionVote(contribution_id=contribution_id, user_id=user.id, value=payload.value))
    db.commit()
    return {"contribution_id": contribution_id, "value": payload.value}


@router.delete("/community/contributions/{contribution_id}/vote", status_code=204)
def remove_vote(contribution_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    current = db.scalar(select(ContributionVote).where(
        ContributionVote.contribution_id == contribution_id, ContributionVote.user_id == user.id
    ))
    if current:
        db.delete(current)
        db.commit()
    return Response(status_code=204)


@router.get("/community/contributions/{contribution_id}/comments", response_model=list[CommentOut])
def list_comments(contribution_id: int, db: Session = Depends(get_db)):
    _allowed_contribution(db, contribution_id)
    rows = db.scalars(select(CommunityComment).where(
        CommunityComment.contribution_id == contribution_id, CommunityComment.removed_at.is_(None)
    ).order_by(CommunityComment.created_at)).all()
    return [{"id": r.id, "owner_id": r.owner_id, "body": r.body, "created_at": r.created_at} for r in rows]


@router.post("/community/contributions/{contribution_id}/comments", response_model=CommentOut, status_code=201)
def add_comment(contribution_id: int, payload: CommentInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _allowed_contribution(db, contribution_id)
    enforce_rate_limit(db, CommunityComment, CommunityComment.owner_id, user.id, limit=30, window_minutes=60, label="comments")
    body = clean_text(payload.body, required=True)
    row = CommunityComment(contribution_id=contribution_id, owner_id=user.id, body=body)
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "owner_id": row.owner_id, "body": row.body, "created_at": row.created_at}


@router.delete("/community/comments/{comment_id}", status_code=204)
def delete_comment(comment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(CommunityComment, comment_id)
    if not row or (row.owner_id != user.id and user.role.value != "admin"):
        raise APIError(404, "not_found", "Comment not found.")
    row.removed_at = datetime.now(timezone.utc)
    row.body = "[removed]"
    db.commit()
    return Response(status_code=204)


@router.get("/community/reviews", response_model=list[ReviewOut])
def list_reviews(
    target_type: ReviewTargetType,
    target_id: int = Query(ge=1),
    db: Session = Depends(get_db),
):
    target_field = {
        ReviewTargetType.PROVIDER: CommunityReview.provider_id,
        ReviewTargetType.MODEL: CommunityReview.model_id,
        ReviewTargetType.OFFERING: CommunityReview.offering_id,
    }[target_type]
    rows = db.scalars(select(CommunityReview).where(
        CommunityReview.target_type == target_type, target_field == target_id,
        CommunityReview.status == CommunityStatus.APPROVED,
    ).order_by(CommunityReview.created_at.desc())).all()
    return [{
        "id": r.id, "owner_id": r.owner_id, "target_type": r.target_type,
        "target_id": target_id, "rating": r.rating, "body": r.body,
        "subjective": True,
        "helpful_count": db.scalar(select(func.count()).select_from(ReviewHelpful).where(ReviewHelpful.review_id == r.id)) or 0,
        "created_at": r.created_at,
    } for r in rows]


@router.post("/community/reviews", status_code=201)
def create_review(payload: ReviewInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    enforce_rate_limit(db, CommunityReview, CommunityReview.owner_id, user.id, limit=5, window_minutes=60, label="reviews")
    target_model, field = {
        ReviewTargetType.PROVIDER: (Provider, "provider_id"),
        ReviewTargetType.MODEL: (Model, "model_id"),
        ReviewTargetType.OFFERING: (Offering, "offering_id"),
    }[payload.target_type]
    if not db.get(target_model, payload.target_id):
        raise APIError(404, "not_found", "Review target not found.")
    duplicate = db.scalar(select(CommunityReview.id).where(
        CommunityReview.owner_id == user.id, CommunityReview.target_type == payload.target_type,
        getattr(CommunityReview, field) == payload.target_id,
        CommunityReview.status != CommunityStatus.REMOVED,
    ))
    if duplicate:
        raise APIError(409, "duplicate_review", "You already reviewed this catalog item.")
    row = CommunityReview(
        owner_id=user.id, target_type=payload.target_type, rating=payload.rating,
        body=clean_text(payload.body, required=True), subjective=True,
        status=CommunityStatus.PENDING, **{field: payload.target_id},
    )
    db.add(row)
    db.commit()
    return {"id": row.id, "status": row.status, "subjective": True, "note": "Review submitted for moderation; subjective experience is not verified fact."}


@router.post("/community/reviews/{review_id}/helpful")
def mark_review_helpful(review_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = _require_approved_review(db, review_id)
    if row.owner_id == user.id:
        raise APIError(409, "self_helpful", "You cannot mark your own review helpful.")
    existing = db.scalar(select(ReviewHelpful).where(ReviewHelpful.review_id == review_id, ReviewHelpful.user_id == user.id))
    if not existing:
        db.add(ReviewHelpful(review_id=review_id, user_id=user.id))
        db.commit()
    count = db.scalar(select(func.count()).select_from(ReviewHelpful).where(ReviewHelpful.review_id == review_id)) or 0
    return {"review_id": review_id, "helpful_count": count}


@router.post("/community/contributions/{contribution_id}/reports", status_code=201)
def report_contribution(contribution_id: int, payload: ReportInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = _allowed_contribution(db, contribution_id)
    if item.owner_id == user.id:
        raise APIError(409, "self_report", "You cannot report your own contribution.")
    enforce_rate_limit(db, ContributionReport, ContributionReport.reporter_id, user.id, limit=10, window_minutes=60, label="reports")
    existing = db.scalar(select(ContributionReport.id).where(
        ContributionReport.contribution_id == contribution_id,
        ContributionReport.reporter_id == user.id, ContributionReport.status == ReportStatus.OPEN,
    ))
    if existing:
        raise APIError(409, "duplicate_report", "You already have an open report for this contribution.")
    row = ContributionReport(
        contribution_id=contribution_id, reporter_id=user.id, reason=payload.reason,
        details=clean_text(payload.details),
    )
    db.add(row)
    db.commit()
    return {"id": row.id, "status": row.status}


@router.post("/workspace/collections/{collection_id}/discoveries/{contribution_id}", status_code=201)
def save_discovery(collection_id: int, contribution_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    collection = db.get(Collection, collection_id)
    if not collection or collection.user_id != user.id:
        raise APIError(404, "not_found", "Collection not found.")
    _allowed_contribution(db, contribution_id)
    existing = db.scalar(select(CollectionContribution.id).where(
        CollectionContribution.collection_id == collection_id,
        CollectionContribution.contribution_id == contribution_id,
    ))
    if existing:
        raise APIError(409, "already_saved", "Discovery is already in this private collection.")
    db.add(CollectionContribution(collection_id=collection_id, contribution_id=contribution_id))
    db.commit()
    return {"collection_id": collection_id, "contribution_id": contribution_id, "private": True}


@router.get("/workspace/collections/{collection_id}/discoveries")
def list_saved_discoveries(collection_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    collection = db.get(Collection, collection_id)
    if not collection or collection.user_id != user.id:
        raise APIError(404, "not_found", "Collection not found.")
    rows = db.scalars(select(Contribution).join(
        CollectionContribution, CollectionContribution.contribution_id == Contribution.id
    ).where(CollectionContribution.collection_id == collection_id)).all()
    return [_contribution_out(db, row) for row in rows]


@router.delete("/workspace/collections/{collection_id}/discoveries/{contribution_id}", status_code=204)
def remove_saved_discovery(collection_id: int, contribution_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    collection = db.get(Collection, collection_id)
    if not collection or collection.user_id != user.id:
        raise APIError(404, "not_found", "Collection not found.")
    row = db.scalar(select(CollectionContribution).where(
        CollectionContribution.collection_id == collection_id,
        CollectionContribution.contribution_id == contribution_id,
    ))
    if row:
        db.delete(row)
        db.commit()
    return Response(status_code=204)


@router.post("/workspace/collections/{collection_id}/publish", response_model=PublicCollectionOut)
def publish_collection(collection_id: int, payload: PublishCollectionInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    collection = db.get(Collection, collection_id)
    if not collection or collection.user_id != user.id:
        raise APIError(404, "not_found", "Collection not found.")
    title = clean_text(payload.title, required=True)
    description = clean_text(payload.public_description)
    existing_ids = set(db.scalars(select(CollectionItem.offering_id).where(
        CollectionItem.collection_id == collection_id,
        CollectionItem.offering_id.in_(payload.offering_ids),
    )).all())
    if existing_ids != set(payload.offering_ids):
        raise APIError(422, "invalid_public_items", "Every public offering must already be in the source collection.")
    if any(not db.get(Offering, oid) for oid in existing_ids):
        raise APIError(422, "invalid_public_items", "A selected offering is no longer available.")
    publication = db.scalar(select(CollectionPublication).where(CollectionPublication.collection_id == collection_id))
    if publication:
        publication.title = title
        publication.public_description = description
        publication.published_at = datetime.now(timezone.utc)
        db.execute(CollectionPublicationItem.__table__.delete().where(CollectionPublicationItem.publication_id == publication.id))
    else:
        publication = CollectionPublication(
            collection_id=collection_id, owner_id=user.id, title=title, public_description=description,
        )
        db.add(publication)
        db.flush()
    for oid in dict.fromkeys(payload.offering_ids):
        db.add(CollectionPublicationItem(publication_id=publication.id, offering_id=oid))
    db.commit()
    db.refresh(publication)
    return _collection_public_out(db, publication)


@router.get("/workspace/collections/{collection_id}/publication", response_model=PublicCollectionOut)
def get_owned_publication(collection_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    collection = db.get(Collection, collection_id)
    if not collection or collection.user_id != user.id:
        raise APIError(404, "not_found", "Collection not found.")
    publication = db.scalar(select(CollectionPublication).where(CollectionPublication.collection_id == collection_id))
    if not publication:
        raise APIError(404, "not_found", "Collection is private.")
    return _collection_public_out(db, publication)


@router.delete("/workspace/collections/{collection_id}/publish", status_code=204)
def unpublish_collection(collection_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    collection = db.get(Collection, collection_id)
    if not collection or collection.user_id != user.id:
        raise APIError(404, "not_found", "Collection not found.")
    publication = db.scalar(select(CollectionPublication).where(CollectionPublication.collection_id == collection_id))
    if publication:
        db.delete(publication)
        db.commit()
    return Response(status_code=204)


@router.get("/community/collections", response_model=dict)
def list_public_collections(q: Optional[str] = Query(default=None, max_length=160), page: int = Query(default=1, ge=1), page_size: int = Query(default=20, ge=1, le=100), db: Session = Depends(get_db)):
    query = select(CollectionPublication)
    if q:
        query = query.where(or_(CollectionPublication.title.ilike(f"%{q}%"), CollectionPublication.public_description.ilike(f"%{q}%")))
    rows = db.scalars(query.order_by(CollectionPublication.published_at.desc())).all()
    total = len(rows)
    start = (page - 1) * page_size
    return {"items": [_collection_public_out(db, row) for row in rows[start:start + page_size]], "total": total, "page": page, "page_size": page_size}


@router.get("/community/collections/{publication_id}", response_model=PublicCollectionOut)
def get_public_collection(publication_id: int, db: Session = Depends(get_db)):
    publication = db.get(CollectionPublication, publication_id)
    if not publication:
        raise APIError(404, "not_found", "Public collection not found.")
    return _collection_public_out(db, publication)


@router.get("/admin/community/moderation")
def moderation_dashboard(user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    contributions = db.scalars(select(Contribution).where(
        Contribution.status == CommunityStatus.PENDING
    ).order_by(Contribution.created_at)).all()
    reviews = db.scalars(select(CommunityReview).where(
        CommunityReview.status == CommunityStatus.PENDING
    ).order_by(CommunityReview.created_at)).all()
    reports = db.scalars(select(ContributionReport).where(
        ContributionReport.status == ReportStatus.OPEN
    ).order_by(ContributionReport.created_at)).all()
    return {
        "pending_contributions": [_contribution_out(db, c) for c in contributions],
        "pending_reviews": [{
            "id": r.id, "owner_id": r.owner_id, "target_type": r.target_type,
            "provider_id": r.provider_id, "model_id": r.model_id, "offering_id": r.offering_id,
            "rating": r.rating, "body": r.body, "subjective": True, "created_at": r.created_at,
        } for r in reviews],
        "open_reports": [{
            "id": r.id, "contribution_id": r.contribution_id, "reporter_id": r.reporter_id,
            "reason": r.reason, "details": r.details, "status": r.status, "created_at": r.created_at,
            "contribution": _contribution_out(db, db.get(Contribution, r.contribution_id)) if db.get(Contribution, r.contribution_id) else None,
        } for r in reports],
        "catalog_corrections": [_contribution_out(db, c) for c in contributions if c.kind == ContributionKind.CATALOG_CORRECTION],
        "notice": "Catalog corrections are proposals only; approval does not alter verified catalog facts.",
    }


@router.post("/admin/community/contributions/{contribution_id}/decision")
def moderate_contribution(contribution_id: int, payload: ModerationInput, moderator: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    item = db.get(Contribution, contribution_id)
    if not item:
        raise APIError(404, "not_found", "Contribution not found.")
    item.status = payload.decision
    item.published_at = datetime.now(timezone.utc) if payload.decision == CommunityStatus.APPROVED else None
    if payload.verification_status:
        item.verification_status = payload.verification_status
    elif item.official_source_url and payload.decision == CommunityStatus.APPROVED:
        item.verification_status = CommunityVerification.SOURCE_LINKED
    db.add(ModerationAction(
        moderator_id=moderator.id, contribution_id=item.id, action="contribution_decision",
        decision=payload.decision.value, note=clean_text(payload.note),
    ))
    db.commit()
    db.refresh(item)
    return _contribution_out(db, item)


@router.post("/admin/community/reviews/{review_id}/decision")
def moderate_review(review_id: int, payload: ModerationInput, moderator: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    item = db.get(CommunityReview, review_id)
    if not item:
        raise APIError(404, "not_found", "Review not found.")
    item.status = payload.decision
    db.add(ModerationAction(
        moderator_id=moderator.id, review_id=item.id, action="review_decision",
        decision=payload.decision.value, note=clean_text(payload.note),
    ))
    db.commit()
    return {"id": item.id, "status": item.status, "subjective": True}


@router.post("/admin/community/reports/{report_id}/decision")
def decide_report(report_id: int, payload: ReportDecisionInput, moderator: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    item = db.get(ContributionReport, report_id)
    if not item:
        raise APIError(404, "not_found", "Report not found.")
    item.status = payload.decision
    contribution = db.get(Contribution, item.contribution_id)
    if contribution and item.reason.value == "stale" and payload.decision == ReportStatus.REVIEWED:
        contribution.verification_status = CommunityVerification.STALE
    db.add(ModerationAction(
        moderator_id=moderator.id, contribution_id=item.contribution_id,
        report_id=item.id, action="report_decision", decision=payload.decision.value,
        note=clean_text(payload.note),
    ))
    db.commit()
    return {"id": item.id, "status": item.status}


@router.get("/admin/community/actions")
def moderation_history(user: User = Depends(get_current_admin), db: Session = Depends(get_db)):
    rows = db.scalars(select(ModerationAction).order_by(ModerationAction.created_at.desc()).limit(200)).all()
    return [{
        "id": r.id, "moderator_id": r.moderator_id, "contribution_id": r.contribution_id,
        "review_id": r.review_id, "report_id": r.report_id, "action": r.action,
        "decision": r.decision, "note": r.note, "created_at": r.created_at,
    } for r in rows]
