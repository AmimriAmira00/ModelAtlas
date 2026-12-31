"""Versioned entities for the V3 Intelligent Project Advisor.

All project data is private to its owner. Unknown values are stored as NULL/empty
collections; scores and evidence coverage are persisted with the scoring and catalog
snapshot versions used to produce them.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import ProjectStatus, RecommendationMode, RequirementOrigin
from app.db.base import Base, TimestampMixin, enum_column, json_column


class Project(Base, TimestampMixin):
    __tablename__ = "projects"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_projects_user_name"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[ProjectStatus] = mapped_column(
        enum_column(ProjectStatus, "project_status", nullable=False), nullable=False, default=ProjectStatus.ACTIVE
    )
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user = relationship("User")
    profiles = relationship("ProjectProfile", back_populates="project", cascade="all, delete-orphan")
    evidence = relationship("ImportedEvidence", back_populates="project", cascade="all, delete-orphan")
    scoring_configs = relationship("ScoringConfig", back_populates="project", cascade="all, delete-orphan")
    recommendations = relationship("Recommendation", back_populates="project", cascade="all, delete-orphan")


class ProjectProfile(Base, TimestampMixin):
    """Immutable version of extracted/confirmed requirements for a project."""
    __tablename__ = "project_profiles"
    __table_args__ = (UniqueConstraint("project_id", "version", name="uq_project_profiles_project_version"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    source: Mapped[RequirementOrigin] = mapped_column(
        enum_column(RequirementOrigin, "profile_source", nullable=False), nullable=False
    )
    confirmed: Mapped[bool] = mapped_column(default=False, nullable=False)
    requirements_json: Mapped[Any] = mapped_column(json_column(), nullable=False)
    missing_json: Mapped[Any] = mapped_column(json_column(), nullable=True)
    contradictions_json: Mapped[Any] = mapped_column(json_column(), nullable=True)
    clarifications_json: Mapped[Any] = mapped_column(json_column(), nullable=True)
    extraction_version: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)

    project = relationship("Project", back_populates="profiles")
    recommendations = relationship("Recommendation", back_populates="profile")


class ImportedEvidence(Base, TimestampMixin):
    """Untrusted imported document plus evidence locations for extracted requirements."""
    __tablename__ = "imported_evidence"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    filename: Mapped[str] = mapped_column(String(260), nullable=False)
    file_type: Mapped[str] = mapped_column(String(40), nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_json: Mapped[Any] = mapped_column(json_column(), nullable=False)
    missing_json: Mapped[Any] = mapped_column(json_column(), nullable=True)
    contradictions_json: Mapped[Any] = mapped_column(json_column(), nullable=True)
    extraction_version: Mapped[str] = mapped_column(String(80), nullable=False)
    ai_assisted: Mapped[bool] = mapped_column(default=False, nullable=False)
    ai_warnings_json: Mapped[Any] = mapped_column(json_column(), nullable=True)

    project = relationship("Project", back_populates="evidence")


class ScoringConfig(Base, TimestampMixin):
    """Persisted weights, usage assumptions, constraints and scoring version."""
    __tablename__ = "scoring_configs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    mode: Mapped[RecommendationMode] = mapped_column(
        enum_column(RecommendationMode, "recommendation_mode", nullable=False), nullable=False
    )
    weights_json: Mapped[Any] = mapped_column(json_column(), nullable=False)
    usage_json: Mapped[Any] = mapped_column(json_column(), nullable=False)
    constraints_json: Mapped[Any] = mapped_column(json_column(), nullable=True)
    scoring_version: Mapped[str] = mapped_column(String(40), nullable=False)

    project = relationship("Project", back_populates="scoring_configs")
    recommendations = relationship("Recommendation", back_populates="config")


class Recommendation(Base, TimestampMixin):
    """A saved, versioned recommendation run tied to a catalog snapshot."""
    __tablename__ = "recommendations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("project_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    config_id: Mapped[int] = mapped_column(ForeignKey("scoring_configs.id", ondelete="CASCADE"), nullable=False, index=True)
    mode: Mapped[RecommendationMode] = mapped_column(
        enum_column(RecommendationMode, "recommendation_mode", nullable=False), nullable=False
    )
    scoring_version: Mapped[str] = mapped_column(String(40), nullable=False)
    catalog_snapshot_json: Mapped[Any] = mapped_column(json_column(), nullable=False)
    summary_json: Mapped[Any] = mapped_column(json_column(), nullable=False)

    project = relationship("Project", back_populates="recommendations")
    profile = relationship("ProjectProfile", back_populates="recommendations")
    config = relationship("ScoringConfig", back_populates="recommendations")
    candidates = relationship("RecommendationCandidate", back_populates="recommendation", cascade="all, delete-orphan")


class RecommendationCandidate(Base, TimestampMixin):
    __tablename__ = "recommendation_candidates"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    recommendation_id: Mapped[int] = mapped_column(
        ForeignKey("recommendations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    offering_id: Mapped[int] = mapped_column(ForeignKey("offerings.id", ondelete="CASCADE"), nullable=False, index=True)
    rank: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    included: Mapped[bool] = mapped_column(default=True, nullable=False)
    score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    criteria_scores_json: Mapped[Any] = mapped_column(json_column(), nullable=True)
    evidence_coverage_json: Mapped[Any] = mapped_column(json_column(), nullable=True)
    explanation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    advantages_json: Mapped[Any] = mapped_column(json_column(), nullable=True)
    limitations_json: Mapped[Any] = mapped_column(json_column(), nullable=True)
    cost_estimate_json: Mapped[Any] = mapped_column(json_column(), nullable=True)
    alternatives_json: Mapped[Any] = mapped_column(json_column(), nullable=True)
    exclusion_reasons_json: Mapped[Any] = mapped_column(json_column(), nullable=True)
    provider_name: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    model_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    deployment_type: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    pricing_json: Mapped[Any] = mapped_column(json_column(), nullable=True)
    documentation_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    pricing_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    benchmark_evidence_json: Mapped[Any] = mapped_column(json_column(), nullable=True)

    recommendation = relationship("Recommendation", back_populates="candidates")
    offering = relationship("Offering")
