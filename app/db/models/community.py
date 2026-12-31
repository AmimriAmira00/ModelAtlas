"""V4 community submissions and explicit public collection snapshots."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy import (
    CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text,
    UniqueConstraint, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import (
    CommunityStatus, CommunityVerification, ContributionKind, ReportReason,
    ReportStatus, ReviewTargetType,
)
from app.db.base import Base, TimestampMixin, enum_column, json_column


class Contribution(Base, TimestampMixin):
    __tablename__ = "community_contributions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    kind: Mapped[ContributionKind] = mapped_column(enum_column(ContributionKind, "contribution_kind", nullable=False), nullable=False)
    status: Mapped[CommunityStatus] = mapped_column(enum_column(CommunityStatus, "contribution_status", nullable=False), nullable=False, default=CommunityStatus.PENDING)
    verification_status: Mapped[CommunityVerification] = mapped_column(enum_column(CommunityVerification, "community_verification", nullable=False), nullable=False, default=CommunityVerification.UNVERIFIED)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    provider_id: Mapped[Optional[int]] = mapped_column(ForeignKey("providers.id", ondelete="SET NULL"), nullable=True, index=True)
    model_id: Mapped[Optional[int]] = mapped_column(ForeignKey("models.id", ondelete="SET NULL"), nullable=True, index=True)
    offering_id: Mapped[Optional[int]] = mapped_column(ForeignKey("offerings.id", ondelete="SET NULL"), nullable=True, index=True)
    official_source_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    category_slugs_json: Mapped[Any] = mapped_column(json_column(), nullable=False, default=list)
    tags_json: Mapped[Any] = mapped_column(json_column(), nullable=False, default=list)
    integration_instructions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    observed_limitations: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    observed_at: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    correction_field: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    proposed_correction: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)


class ContributionRevision(Base, TimestampMixin):
    __tablename__ = "community_contribution_revisions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    contribution_id: Mapped[int] = mapped_column(ForeignKey("community_contributions.id", ondelete="CASCADE"), nullable=False, index=True)
    editor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    revision_number: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_json: Mapped[Any] = mapped_column(json_column(), nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)

    __table_args__ = (UniqueConstraint("contribution_id", "revision_number", name="uq_contribution_revision_number"),)


class ContributionVote(Base, TimestampMixin):
    __tablename__ = "community_contribution_votes"
    __table_args__ = (
        UniqueConstraint("contribution_id", "user_id", name="uq_contribution_vote_user"),
        CheckConstraint("value IN (-1, 1)", name="ck_contribution_vote_value"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    contribution_id: Mapped[int] = mapped_column(ForeignKey("community_contributions.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    value: Mapped[int] = mapped_column(Integer, nullable=False)


class CommunityComment(Base, TimestampMixin):
    __tablename__ = "community_comments"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    contribution_id: Mapped[int] = mapped_column(ForeignKey("community_contributions.id", ondelete="CASCADE"), nullable=False, index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    removed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class CommunityReview(Base, TimestampMixin):
    __tablename__ = "community_reviews"
    __table_args__ = (
        CheckConstraint("rating >= 1 AND rating <= 5", name="ck_community_review_rating"),
        CheckConstraint(
            "(target_type = 'provider' AND provider_id IS NOT NULL AND model_id IS NULL AND offering_id IS NULL) OR "
            "(target_type = 'model' AND provider_id IS NULL AND model_id IS NOT NULL AND offering_id IS NULL) OR "
            "(target_type = 'offering' AND provider_id IS NULL AND model_id IS NULL AND offering_id IS NOT NULL)",
            name="ck_community_review_one_target",
        ),
        UniqueConstraint("owner_id", "target_type", "provider_id", "model_id", "offering_id", name="uq_community_review_owner_target"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    target_type: Mapped[ReviewTargetType] = mapped_column(enum_column(ReviewTargetType, "review_target_type", nullable=False), nullable=False)
    provider_id: Mapped[Optional[int]] = mapped_column(ForeignKey("providers.id", ondelete="CASCADE"), nullable=True, index=True)
    model_id: Mapped[Optional[int]] = mapped_column(ForeignKey("models.id", ondelete="CASCADE"), nullable=True, index=True)
    offering_id: Mapped[Optional[int]] = mapped_column(ForeignKey("offerings.id", ondelete="CASCADE"), nullable=True, index=True)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    subjective: Mapped[bool] = mapped_column(default=True, nullable=False)
    status: Mapped[CommunityStatus] = mapped_column(enum_column(CommunityStatus, "review_status", nullable=False), nullable=False, default=CommunityStatus.PENDING)


class ReviewHelpful(Base, TimestampMixin):
    __tablename__ = "community_review_helpful"
    __table_args__ = (UniqueConstraint("review_id", "user_id", name="uq_review_helpful_user"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    review_id: Mapped[int] = mapped_column(ForeignKey("community_reviews.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)


class ContributionReport(Base, TimestampMixin):
    __tablename__ = "community_contribution_reports"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    contribution_id: Mapped[int] = mapped_column(ForeignKey("community_contributions.id", ondelete="CASCADE"), nullable=False, index=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    reason: Mapped[ReportReason] = mapped_column(enum_column(ReportReason, "contribution_report_reason", nullable=False), nullable=False)
    details: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    status: Mapped[ReportStatus] = mapped_column(enum_column(ReportStatus, "contribution_report_status", nullable=False), nullable=False, default=ReportStatus.OPEN)


class ModerationAction(Base):
    __tablename__ = "community_moderation_actions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    moderator_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    contribution_id: Mapped[Optional[int]] = mapped_column(ForeignKey("community_contributions.id", ondelete="SET NULL"), nullable=True, index=True)
    review_id: Mapped[Optional[int]] = mapped_column(ForeignKey("community_reviews.id", ondelete="SET NULL"), nullable=True)
    report_id: Mapped[Optional[int]] = mapped_column(ForeignKey("community_contribution_reports.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    decision: Mapped[str] = mapped_column(String(40), nullable=False)
    note: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"), nullable=False)


class CollectionPublication(Base, TimestampMixin):
    """Explicit public projection; never serializes the private Collection row."""
    __tablename__ = "community_collection_publications"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    collection_id: Mapped[int] = mapped_column(ForeignKey("collections.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    public_description: Mapped[Optional[str]] = mapped_column(String(1200), nullable=True)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"), nullable=False, index=True)


class CollectionPublicationItem(Base):
    __tablename__ = "community_collection_publication_items"
    __table_args__ = (UniqueConstraint("publication_id", "offering_id", name="uq_publication_offering"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    publication_id: Mapped[int] = mapped_column(ForeignKey("community_collection_publications.id", ondelete="CASCADE"), nullable=False, index=True)
    offering_id: Mapped[int] = mapped_column(ForeignKey("offerings.id", ondelete="CASCADE"), nullable=False, index=True)


class CollectionContribution(Base, TimestampMixin):
    """Private saved-discovery membership in an existing private collection."""
    __tablename__ = "collection_community_contributions"
    __table_args__ = (UniqueConstraint("collection_id", "contribution_id", name="uq_collection_saved_contribution"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    collection_id: Mapped[int] = mapped_column(ForeignKey("collections.id", ondelete="CASCADE"), nullable=False, index=True)
    contribution_id: Mapped[int] = mapped_column(ForeignKey("community_contributions.id", ondelete="CASCADE"), nullable=False, index=True)
