"""V3 private project advisor API routes (all require authentication)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Query, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.core.config import get_settings
from app.core.enums import EXTRACTION_VERSION, ProjectStatus, RecommendationMode, RequirementOrigin
from app.core.errors import APIError
from app.db.models import Project, User
from app.db.session import get_db
from app.projects import service
from app.projects.analysis import extract_requirements
from app.projects.engine import catalog_items_from_db, estimate_cost, recommend
from app.projects.llm import run_ai_assisted_extraction
from app.projects.schemas import (
    ClarificationAnswer, CostEstimateRequest, ProfileOut, ProjectCreate, ProjectOut,
    ProjectUpdate, RecommendationRequest, Requirements, UsageAssumptions, Weights,
)

router = APIRouter(prefix="/api/v1", tags=["projects"])

ALLOWED_EXTENSIONS = {".md", ".markdown", ".txt"}
ALLOWED_MEDIA_TYPES = {
    "text/plain", "text/markdown", "application/octet-stream", "text/x-markdown", ""
}


class AnalysisTextRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    description: str = Field(min_length=1, max_length=100_000)
    use_ai_assisted: bool = False
    consent_to_external: bool = False
    ai_provider: Optional[str] = None


class CompareRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    offering_ids: list[int] = Field(min_length=1, max_length=8)


def _run_extraction(text: str, use_ai: bool, consent: bool, provider: Optional[str]) -> dict[str, Any]:
    """Run deterministic extraction; AI patch is opt-in, redacted and consent-gated."""
    ai_patch: Optional[dict[str, Any]] = None
    if use_ai:
        ai_patch = run_ai_assisted_extraction(
            text, provider_name=provider, consent_to_external=consent
        )
    result = extract_requirements(text, ai_patch=ai_patch)
    warnings = result.warnings
    if ai_patch and ai_patch.get("provider"):
        warnings.append(f"AI-assisted provider used: {ai_patch['provider']}")
    return {
        "result": result,
        "evidence": [e.model_dump() for e in result.evidence],
        "warnings": warnings,
        "ai_assisted": bool(ai_patch and ai_patch.get("provider")),
    }


# --- Project CRUD ---
@router.post("/projects", response_model=ProjectOut, status_code=201)
def create_project(
    payload: ProjectCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectOut:
    existing = db.query(Project).filter(Project.user_id == user.id, Project.name == payload.name).first()
    if existing:
        raise APIError(409, "conflict", "A project with this name already exists.")
    project = Project(user_id=user.id, name=payload.name.strip(), description=payload.description)
    db.add(project)
    db.commit()
    db.refresh(project)
    return service.project_out(db, project)


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(
    status_filter: Optional[ProjectStatus] = Query(default=None, alias="status"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ProjectOut]:
    q = db.query(Project).filter(Project.user_id == user.id)
    if status_filter is not None:
        q = q.filter(Project.status == status_filter)
    projects = q.order_by(Project.updated_at.desc(), Project.id.desc()).all()
    return [service.project_out(db, p) for p in projects]


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectOut:
    return service.project_out(db, service.get_owned_project(db, user.id, project_id))


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: int,
    payload: ProjectUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectOut:
    project = service.get_owned_project(db, user.id, project_id)
    if payload.name is not None:
        name = payload.name.strip()
        conflict = db.query(Project).filter(
            Project.user_id == user.id, Project.name == name, Project.id != project.id
        ).first()
        if conflict:
            raise APIError(409, "conflict", "A project with this name already exists.")
        project.name = name
    if payload.description is not None:
        project.description = payload.description
    db.commit()
    db.refresh(project)
    return service.project_out(db, project)


@router.post("/projects/{project_id}/archive", response_model=ProjectOut)
def archive_project(
    project_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectOut:
    project = service.get_owned_project(db, user.id, project_id)
    service.archive_project(project)
    db.commit()
    db.refresh(project)
    return service.project_out(db, project)


@router.post("/projects/{project_id}/restore", response_model=ProjectOut)
def restore_project(
    project_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProjectOut:
    project = service.get_owned_project(db, user.id, project_id)
    service.restore_project(project)
    db.commit()
    db.refresh(project)
    return service.project_out(db, project)


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(
    project_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    db.delete(service.get_owned_project(db, user.id, project_id))
    db.commit()


# --- Requirements and import ---
@router.post("/projects/{project_id}/requirements", response_model=ProfileOut, status_code=201)
def save_requirements(
    project_id: int,
    payload: Requirements,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    project = service.get_owned_project(db, user.id, project_id)
    from app.projects.analysis import _build_clarifications, _detect_contradictions, _is_missing, ESSENTIAL_FIELDS

    missing = [f for f in ESSENTIAL_FIELDS if _is_missing(payload, f)]
    if payload.expected_request_volume is None:
        missing.append("expected_request_volume")
    profile = service.create_profile(
        db, project.id, payload, source=RequirementOrigin.USER, confirmed=True,
        missing=missing, contradictions=_detect_contradictions([], payload),
        clarifications=[c.model_dump() for c in _build_clarifications(missing, [], payload)],
        extraction_version="user-structured",
    )
    db.commit()
    db.refresh(profile)
    return service.profile_out(profile)


@router.post("/projects/{project_id}/analyze-text")
def analyze_text(
    project_id: int,
    payload: AnalysisTextRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    project = service.get_owned_project(db, user.id, project_id)
    if payload.use_ai_assisted and payload.consent_to_external and not get_settings().enable_ai_analysis:
        raise APIError(400, "ai_disabled", "AI-assisted analysis is not enabled on this deployment.")
    out = _run_extraction(payload.description, payload.use_ai_assisted, payload.consent_to_external, payload.ai_provider)
    result = out["result"]
    evidence_row = service.store_evidence(
        db, project.id, filename="manual-description.txt", file_type="text/plain",
        raw_text=payload.description, evidence=out["evidence"], missing=result.missing,
        contradictions=result.contradictions, ai_assisted=out["ai_assisted"], ai_warnings=out["warnings"],
    )
    profile = service.create_profile(
        db, project.id, result.requirements, source=RequirementOrigin.AI_ASSISTED if out["ai_assisted"] else RequirementOrigin.INFERRED,
        confirmed=False, missing=result.missing, contradictions=result.contradictions,
        clarifications=[c.model_dump() for c in result.clarifications],
    )
    db.commit()
    return {
        "evidence_id": evidence_row.id,
        "extraction_version": EXTRACTION_VERSION,
        "profile": service.profile_out(profile),
        "evidence": out["evidence"],
        "missing": result.missing,
        "contradictions": result.contradictions,
        "clarifications": [c.model_dump() for c in result.clarifications],
        "warnings": out["warnings"],
    }


@router.post("/projects/{project_id}/import")
async def import_document(
    project_id: int,
    file: UploadFile = File(...),
    use_ai_assisted: bool = False,
    consent_to_external: bool = False,
    ai_provider: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Upload README.md or plain text. Contents are untrusted and never executed."""
    project = service.get_owned_project(db, user.id, project_id)
    settings = get_settings()
    filename = Path(file.filename or "README.md").name
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise APIError(400, "invalid_file_type", "Only .md, .markdown and .txt files are allowed.")
    if file.content_type and file.content_type.lower() not in ALLOWED_MEDIA_TYPES:
        raise APIError(400, "invalid_file_type", "Only plain text or Markdown uploads are allowed.")
    raw = await file.read(settings.max_import_bytes + 1)
    if len(raw) > settings.max_import_bytes:
        raise APIError(413, "file_too_large", f"File exceeds the {settings.max_import_bytes} byte limit.")
    if b"\x00" in raw:
        raise APIError(400, "invalid_content", "Binary content is not allowed.")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise APIError(400, "invalid_encoding", "File must be valid UTF-8 text.") from exc
    if not text.strip():
        raise APIError(400, "empty_document", "Uploaded document is empty.")
    if use_ai_assisted and consent_to_external and not settings.enable_ai_analysis:
        raise APIError(400, "ai_disabled", "AI-assisted analysis is not enabled on this deployment.")
    out = _run_extraction(text, use_ai_assisted, consent_to_external, ai_provider)
    result = out["result"]
    evidence_row = service.store_evidence(
        db, project.id, filename=filename, file_type=ext.lstrip("."),
        raw_text=text, evidence=out["evidence"], missing=result.missing,
        contradictions=result.contradictions, ai_assisted=out["ai_assisted"], ai_warnings=out["warnings"],
    )
    profile = service.create_profile(
        db, project.id, result.requirements,
        source=RequirementOrigin.AI_ASSISTED if out["ai_assisted"] else RequirementOrigin.INFERRED,
        confirmed=False, missing=result.missing, contradictions=result.contradictions,
        clarifications=[c.model_dump() for c in result.clarifications],
    )
    db.commit()
    return {
        "evidence_id": evidence_row.id,
        "filename": filename,
        "extraction_version": EXTRACTION_VERSION,
        "profile": service.profile_out(profile),
        "evidence": out["evidence"],
        "missing": result.missing,
        "contradictions": result.contradictions,
        "clarifications": [c.model_dump() for c in result.clarifications],
        "warnings": out["warnings"],
    }


@router.get("/projects/{project_id}/evidence")
def list_evidence(
    project_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    project = service.get_owned_project(db, user.id, project_id)
    from app.db.models import ImportedEvidence

    rows = db.query(ImportedEvidence).filter(ImportedEvidence.project_id == project.id).order_by(ImportedEvidence.id.desc()).all()
    return [
        {
            "id": r.id, "filename": r.filename, "file_type": r.file_type,
            "size_bytes": r.size_bytes, "content_sha256": r.content_sha256,
            "evidence": r.evidence_json, "missing": r.missing_json,
            "contradictions": r.contradictions_json, "extraction_version": r.extraction_version,
            "ai_assisted": r.ai_assisted, "ai_warnings": r.ai_warnings_json,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/projects/{project_id}/profiles", response_model=list[ProfileOut])
def list_profiles(
    project_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ProfileOut]:
    project = service.get_owned_project(db, user.id, project_id)
    from app.db.models import ProjectProfile

    rows = db.query(ProjectProfile).filter(ProjectProfile.project_id == project.id).order_by(ProjectProfile.version.desc()).all()
    return [service.profile_out(r) for r in rows]


@router.post("/projects/{project_id}/profiles/{profile_id}/confirm", response_model=ProfileOut)
def confirm_profile(
    project_id: int,
    profile_id: int,
    payload: ClarificationAnswer,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    """Apply user answers/edits to extracted requirements and create a confirmed version."""
    project = service.get_owned_project(db, user.id, project_id)
    from app.db.models import ProjectProfile

    base = db.query(ProjectProfile).filter(
        ProjectProfile.id == profile_id, ProjectProfile.project_id == project.id
    ).first()
    if base is None:
        raise APIError(404, "not_found", "Profile not found.")
    data = Requirements.model_validate(base.requirements_json or {}).model_dump()
    for key, value in payload.answers.items():
        if key not in data:
            raise APIError(422, "validation_error", f"Unknown requirement field: {key}")
        data[key] = value
    merged = Requirements.model_validate(data)
    profile = service.create_profile(
        db, project.id, merged, source=base.source, confirmed=payload.confirm,
        missing=base.missing_json or [], contradictions=base.contradictions_json or [],
        clarifications=base.clarifications_json or [], extraction_version=base.extraction_version,
    )
    db.commit()
    db.refresh(profile)
    return service.profile_out(profile)


# --- Recommendations and cost ---
@router.post("/projects/{project_id}/recommendations", status_code=201)
def create_recommendation(
    project_id: int,
    payload: RecommendationRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    project = service.get_owned_project(db, user.id, project_id)
    profile = service.latest_profile(db, project.id)
    if profile is None:
        raise APIError(400, "missing_requirements", "Save or import project requirements before generating recommendations.")
    if not profile.confirmed and not payload.confirm_requirements:
        raise APIError(
            409, "confirmation_required",
            "Confirm or edit extracted requirements before generating recommendations.",
        )
    if payload.use_ai_assisted and payload.consent_to_external and not get_settings().enable_ai_analysis:
        raise APIError(400, "ai_disabled", "AI-assisted analysis is not enabled on this deployment.")
    req = Requirements.model_validate(profile.requirements_json or {})
    items = catalog_items_from_db(db)
    benchmark_evidence = {}
    if payload.benchmark_run_ids:
        from app.benchmarks.service import compatible_recommendation_evidence

        benchmark_evidence = compatible_recommendation_evidence(
            db, user.id, payload.benchmark_run_ids, req.required_tasks or []
        )
    result = recommend(
        items, req, payload.mode, payload.usage, payload.weights,
        benchmark_evidence=benchmark_evidence,
    )
    rec = service.persist_recommendation(db, project.id, profile.id, result, payload.usage.model_dump())
    db.commit()
    db.refresh(rec)
    return service.recommendation_out(rec)


@router.get("/projects/{project_id}/recommendations")
def list_recommendations(
    project_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    project = service.get_owned_project(db, user.id, project_id)
    from app.db.models import Recommendation

    rows = db.query(Recommendation).filter(Recommendation.project_id == project.id).order_by(Recommendation.id.desc()).all()
    return [service.recommendation_out(r) for r in rows]


@router.get("/projects/{project_id}/recommendations/{recommendation_id}")
def get_recommendation(
    project_id: int,
    recommendation_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    project = service.get_owned_project(db, user.id, project_id)
    return service.recommendation_out(service.get_recommendation(db, project.id, recommendation_id))


@router.post("/projects/{project_id}/recommendations/{recommendation_id}/compare")
def compare_recommendation(
    project_id: int,
    recommendation_id: int,
    payload: CompareRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    project = service.get_owned_project(db, user.id, project_id)
    rec = service.get_recommendation(db, project.id, recommendation_id)
    wanted = set(payload.offering_ids)
    rows = [c for c in rec.candidates if c.offering_id in wanted]
    if len(rows) != len(wanted):
        raise APIError(404, "not_found", "One or more offerings are not part of this recommendation.")
    return {
        "recommendation_id": rec.id,
        "mode": rec.mode,
        "scoring_version": rec.scoring_version,
        "catalog_snapshot": rec.catalog_snapshot_json,
        "summary": rec.summary_json,
        "comparison": [service._candidate_out(c) for c in sorted(rows, key=lambda x: (x.rank is None, x.rank or 0, x.offering_id))],
    }


@router.post("/advisor/cost-estimate")
def cost_estimate(
    payload: CostEstimateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    from app.db.models import Offering

    offering = db.get(Offering, payload.offering_id)
    if offering is None:
        raise APIError(404, "not_found", "Offering not found.")
    items = catalog_items_from_db(db)
    item = next((i for i in items if i.offering_id == offering.id), None)
    if item is None:
        raise APIError(404, "not_found", "Offering not found.")
    return {"offering_id": item.offering_id, "usage": payload.usage.model_dump(), "estimate": estimate_cost(item, payload.usage)}
