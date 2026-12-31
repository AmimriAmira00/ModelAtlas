from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

from app.core.enums import (
    CommunityStatus, CommunityVerification, ContributionKind, ReportReason,
    ReportStatus, ReviewTargetType,
)


class ContributionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: ContributionKind
    title: str = Field(min_length=4, max_length=180)
    description: str = Field(min_length=10, max_length=8000)
    provider_id: Optional[int] = Field(default=None, ge=1)
    model_id: Optional[int] = Field(default=None, ge=1)
    offering_id: Optional[int] = Field(default=None, ge=1)
    official_source_url: Optional[HttpUrl] = None
    category_slugs: list[str] = Field(default_factory=list, max_length=12)
    tags: list[str] = Field(default_factory=list, max_length=15)
    integration_instructions: Optional[str] = Field(default=None, max_length=12000)
    observed_limitations: Optional[str] = Field(default=None, max_length=5000)
    observed_at: Optional[date] = None
    correction_field: Optional[str] = Field(default=None, max_length=80)
    proposed_correction: Optional[str] = Field(default=None, max_length=3000)
    revision_reason: Optional[str] = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def correction_fields_required(self):
        if self.kind == ContributionKind.CATALOG_CORRECTION and not (self.correction_field and self.proposed_correction):
            raise ValueError("Catalog corrections require correction_field and proposed_correction.")
        return self


class VoteInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: int = Field(ge=-1, le=1)

    @model_validator(mode="after")
    def valid_vote(self):
        if self.value == 0:
            raise ValueError("Vote must be -1 or 1.")
        return self


class CommentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(min_length=2, max_length=3000)


class ReviewInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    target_type: ReviewTargetType
    target_id: int = Field(ge=1)
    rating: int = Field(ge=1, le=5)
    body: str = Field(min_length=10, max_length=5000)


class ReportInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: ReportReason
    details: Optional[str] = Field(default=None, max_length=1000)


class ModerationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: CommunityStatus
    note: Optional[str] = Field(default=None, max_length=1000)
    verification_status: Optional[CommunityVerification] = None


class ReportDecisionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: ReportStatus
    note: Optional[str] = Field(default=None, max_length=1000)


class PublishCollectionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=3, max_length=180)
    public_description: Optional[str] = Field(default=None, max_length=1200)
    offering_ids: list[int] = Field(min_length=1, max_length=200)


class ContributionOut(BaseModel):
    id: int
    owner_id: int
    kind: ContributionKind
    status: CommunityStatus
    verification_status: CommunityVerification
    title: str
    description: str
    provider_id: Optional[int]
    provider_name: Optional[str]
    model_id: Optional[int]
    model_name: Optional[str]
    offering_id: Optional[int]
    deployment_type: Optional[str]
    official_source_url: Optional[str]
    category_slugs: list[str]
    tags: list[str]
    integration_instructions: Optional[str]
    observed_limitations: Optional[str]
    observed_at: Optional[date]
    correction_field: Optional[str]
    proposed_correction: Optional[str]
    created_at: datetime
    updated_at: datetime
    published_at: Optional[datetime]
    upvotes: int = 0
    downvotes: int = 0
    score: int = 0
    comment_count: int = 0
    popularity_note: str = "Popularity reflects community activity, not model quality."
    fact_status_note: str = "Community-submitted experience; not a verified provider fact."


class RevisionOut(BaseModel):
    revision_number: int
    editor_id: int
    snapshot: dict
    reason: Optional[str]
    created_at: datetime


class CommentOut(BaseModel):
    id: int
    owner_id: int
    body: str
    created_at: datetime


class ReviewOut(BaseModel):
    id: int
    owner_id: int
    target_type: ReviewTargetType
    target_id: int
    rating: int
    body: str
    subjective: bool = True
    helpful_count: int
    created_at: datetime
    note: str = "Subjective user experience; not a verified provider fact."


class PublicCollectionOut(BaseModel):
    id: int
    owner_id: int
    title: str
    public_description: Optional[str]
    published_at: datetime
    offerings: list[dict]
