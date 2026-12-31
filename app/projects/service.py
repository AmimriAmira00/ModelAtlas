"""Database operations for private versioned project advisor entities."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.enums import EXTRACTION_VERSION, ProjectStatus, RequirementOrigin
from app.core.errors import APIError
from app.db.models import (
    ImportedEvidence, Project, ProjectProfile, Recommendation, RecommendationCandidate, ScoringConfig,
)
from app.projects.schemas import ProjectOut, ProfileOut, Requirements


def get_owned_project(session: Session, user_id: int, project_id: int) -> Project:
    """Return the project only if owned by the user; otherwise 404 (no existence leak)."""
    project = (
        session.query(Project)
        .filter(Project.id == project_id, Project.user_id == user_id)
        .first()
    )
    if project is None:
        raise APIError(404, "not_found", "Project not found.")
    return project


def project_out(session: Session, project: Project) -> ProjectOut:
    profile_version = session.query(func.max(ProjectProfile.version)).filter(
        ProjectProfile.project_id == project.id
    ).scalar() or 0
    rec_count = session.query(func.count(Recommendation.id)).filter(
        Recommendation.project_id == project.id
    ).scalar() or 0
    return ProjectOut(
        id=project.id, name=project.name, description=project.description,
        status=project.status, created_at=project.created_at, updated_at=project.updated_at,
        archived_at=project.archived_at, latest_profile_version=profile_version,
        recommendation_count=rec_count,
    )


def profile_out(profile: ProjectProfile) -> ProfileOut:
    return ProfileOut(
        id=profile.id, project_id=profile.project_id, version=profile.version,
        source=profile.source, confirmed=profile.confirmed,
        requirements=Requirements.model_validate(profile.requirements_json or {}),
        missing=profile.missing_json or [], contradictions=profile.contradictions_json or [],
        clarifications=profile.clarifications_json or [],
        extraction_version=profile.extraction_version, created_at=profile.created_at,
    )


def next_profile_version(session: Session, project_id: int) -> int:
    latest = session.query(func.max(ProjectProfile.version)).filter(
        ProjectProfile.project_id == project_id
    ).scalar()
    return (latest or 0) + 1


def create_profile(
    session: Session,
    project_id: int,
    requirements: Requirements,
    *,
    source: RequirementOrigin,
    confirmed: bool,
    missing: list[str],
    contradictions: list[str],
    clarifications: list[dict[str, Any]],
    extraction_version: Optional[str] = EXTRACTION_VERSION,
) -> ProjectProfile:
    profile = ProjectProfile(
        project_id=project_id,
        version=next_profile_version(session, project_id),
        source=source,
        confirmed=confirmed,
        requirements_json=requirements.model_dump(),
        missing_json=missing,
        contradictions_json=contradictions,
        clarifications_json=clarifications,
        extraction_version=extraction_version,
    )
    session.add(profile)
    session.flush()
    return profile


def latest_profile(session: Session, project_id: int) -> Optional[ProjectProfile]:
    return (
        session.query(ProjectProfile)
        .filter(ProjectProfile.project_id == project_id)
        .order_by(ProjectProfile.version.desc())
        .first()
    )


def store_evidence(
    session: Session,
    project_id: int,
    *,
    filename: str,
    file_type: str,
    raw_text: str,
    evidence: list[dict[str, Any]],
    missing: list[str],
    contradictions: list[str],
    ai_assisted: bool,
    ai_warnings: list[str],
) -> ImportedEvidence:
    row = ImportedEvidence(
        project_id=project_id,
        filename=filename[:260],
        file_type=file_type,
        content_sha256=hashlib.sha256(raw_text.encode("utf-8")).hexdigest(),
        size_bytes=len(raw_text.encode("utf-8")),
        raw_text=raw_text,
        evidence_json=evidence,
        missing_json=missing,
        contradictions_json=contradictions,
        extraction_version=EXTRACTION_VERSION,
        ai_assisted=ai_assisted,
        ai_warnings_json=ai_warnings,
    )
    session.add(row)
    session.flush()
    return row


def get_recommendation(session: Session, project_id: int, recommendation_id: int) -> Recommendation:
    row = (
        session.query(Recommendation)
        .filter(Recommendation.id == recommendation_id, Recommendation.project_id == project_id)
        .first()
    )
    if row is None:
        raise APIError(404, "not_found", "Recommendation not found.")
    return row


def recommendation_out(rec: Recommendation) -> dict[str, Any]:
    return {
        "id": rec.id,
        "project_id": rec.project_id,
        "profile_id": rec.profile_id,
        "config_id": rec.config_id,
        "mode": rec.mode,
        "scoring_version": rec.scoring_version,
        "catalog_snapshot": rec.catalog_snapshot_json,
        "summary": rec.summary_json,
        "created_at": rec.created_at,
        "candidates": [_candidate_out(c) for c in sorted(
            (x for x in rec.candidates if x.included),
            key=lambda x: (x.rank is None, x.rank or 0, x.offering_id),
        )],
        "excluded": [_candidate_out(c) for c in sorted(
            (x for x in rec.candidates if not x.included), key=lambda x: x.offering_id
        )],
    }


def _candidate_out(c: RecommendationCandidate) -> dict[str, Any]:
    return {
        "id": c.id,
        "offering_id": c.offering_id,
        "rank": c.rank,
        "included": c.included,
        "score": c.score,
        "provider": c.provider_name,
        "model": c.model_name,
        "deployment_type": c.deployment_type,
        "pricing": c.pricing_json,
        "documentation_url": c.documentation_url,
        "pricing_url": c.pricing_url,
        "benchmark_evidence": c.benchmark_evidence_json,
        "criteria_scores": c.criteria_scores_json,
        "evidence_coverage": c.evidence_coverage_json,
        "explanation": c.explanation,
        "advantages": c.advantages_json or [],
        "limitations": c.limitations_json or [],
        "cost_estimate": c.cost_estimate_json,
        "alternatives": c.alternatives_json,
        "exclusion_reasons": c.exclusion_reasons_json or [],
    }


def persist_recommendation(
    session: Session, project_id: int, profile_id: int, result: dict[str, Any], usage: dict[str, Any]
) -> Recommendation:
    config = ScoringConfig(
        project_id=project_id,
        mode=result["mode"],
        weights_json=result["weights"],
        usage_json=usage,
        constraints_json={"scoring_version": result["scoring_version"]},
        scoring_version=result["scoring_version"],
    )
    session.add(config)
    session.flush()
    rec = Recommendation(
        project_id=project_id,
        profile_id=profile_id,
        config_id=config.id,
        mode=result["mode"],
        scoring_version=result["scoring_version"],
        catalog_snapshot_json=result["catalog_snapshot"],
        summary_json=result["summary"],
    )
    session.add(rec)
    session.flush()
    for cand in result["candidates"]:
        session.add(RecommendationCandidate(
            recommendation_id=rec.id, offering_id=cand["offering_id"],
            rank=cand["rank"], included=True, score=cand["score"],
            criteria_scores_json=cand["criteria_scores"],
            evidence_coverage_json=cand["evidence_coverage"],
            explanation=cand["explanation"],
            advantages_json=cand["advantages"],
            limitations_json=cand["limitations"],
            cost_estimate_json=cand["cost_estimate"],
            alternatives_json=cand["alternatives"],
            exclusion_reasons_json=[],
            provider_name=cand["provider"],
            model_name=cand["model"],
            deployment_type=cand["deployment_type"],
            pricing_json=cand["pricing"],
            documentation_url=cand["documentation_url"],
            pricing_url=cand["pricing_url"],
            benchmark_evidence_json=cand.get("benchmark_evidence"),
        ))
    for exc in result["excluded"]:
        session.add(RecommendationCandidate(
            recommendation_id=rec.id, offering_id=exc["offering_id"],
            rank=None, included=False, score=None,
            criteria_scores_json=None,
            evidence_coverage_json=None,
            explanation="Excluded by hard constraints before scoring.",
            advantages_json=[],
            limitations_json=[],
            cost_estimate_json=exc["cost_estimate"],
            alternatives_json=None,
            exclusion_reasons_json=exc["exclusion_reasons"],
            provider_name=exc["provider"],
            model_name=exc["model"],
            deployment_type=exc["deployment_type"],
            pricing_json=exc["pricing"],
            documentation_url=exc["documentation_url"],
            pricing_url=exc["pricing_url"],
            benchmark_evidence_json=None,
        ))
    session.flush()
    return rec


def archive_project(project: Project) -> None:
    project.status = ProjectStatus.ARCHIVED
    project.archived_at = datetime.now(timezone.utc)


def restore_project(project: Project) -> None:
    project.status = ProjectStatus.ACTIVE
    project.archived_at = None
