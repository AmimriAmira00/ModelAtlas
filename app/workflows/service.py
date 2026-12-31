"""Owner-scoped project, evidence and version storage."""
import re

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.benchmarks.service import compatible_recommendation_evidence
from app.community.security import assert_no_secrets
from app.core.config import get_settings
from app.core.enums import BenchmarkRunStatus
from app.core.errors import APIError
from app.db.models import (BenchmarkRun, Project, ProjectProfile, Workflow, WorkflowEdge,
                           WorkflowNode, WorkflowVersion)
from app.projects.analysis import extract_requirements
from app.projects.engine import catalog_items_from_db
from app.projects.schemas import Requirements
from app.workflows.graph import Draft, invalid
from app.workflows.planner import plan
from app.workflows.templates import ALIASES


def check_content(value):
    assert_no_secrets(value, label="workflow")
    settings = get_settings()
    keys = [settings.openai_api_key, settings.gemini_api_key]
    text = str(value)
    if any(k and k in text for k in keys) or re.search(
        r"(?i)(?:\b(?:api[ _-]?key|secret|password|token|authorization)\s*[:=]|\bbearer\s+\S+|"
        r"://[^\s/]+@|-----BEGIN .*PRIVATE KEY|\\x00)", text
    ):
        invalid("Remove credentials and control characters from workflow content.")


def matches_catalog(summary, catalog):
    linked = [m for m in summary["models"].values() if m.get("offering_id")]
    for model in linked:
        item = catalog.get(model["offering_id"])
        if (not item or model["provider"] == "mock" or model["execution_failures"]
                or not model.get("successful_samples")
                or model["model"] not in (item.model_name, item.model_version, item.offering_slug)
                or (model.get("model_version") and model["model_version"] != item.model_version)):
            return False
        if model["provider"] == "ollama" and item.deployment_type != "local":
            return False
        if model["provider"] == "gemini" and "gemini" not in item.provider_name.lower():
            return False
    return bool(linked)


def analyze(db: Session, owner: int, draft: Draft):
    check_content(draft.model_dump())
    if draft.profile_id:
        profile = db.scalar(select(ProjectProfile).join(Project).where(
            ProjectProfile.id == draft.profile_id, Project.user_id == owner))
        if not profile:
            raise APIError(404, "not_found", "Profile not found.")
        if not profile.confirmed:
            raise APIError(409, "unconfirmed", "Confirm the project profile first.")
        req = Requirements.model_validate(profile.requirements_json)
        objective = req.objectives or ", ".join(req.required_tasks or req.features) or profile.project.name
        draft = draft.model_copy(update={"objective": objective[:4000]})
    else:
        try:
            req = extract_requirements(draft.objective).requirements
        except (ValidationError, ValueError, OverflowError):
            invalid("Check numeric requirements in the objective.")
        # V3 uses broad substring hints (e.g. 'rag' in 'storage'). Templates handle task inference.
        req.required_tasks = []
        if re.search(r"\b(locally|local only|on.device|on my machine)\b", draft.objective, re.I):
            req.deployment_type = "local"
        if re.search(r"no cloud|stay (?:on device|local)|never leave|without external", draft.objective, re.I):
            req.data_may_leave_local = False
        budget = re.search(r"\$\s*(\d{1,12}(?:\.\d+)?)\s*(?:/|a |per )?month\b", draft.objective, re.I)
        if budget:
            req.monthly_budget_usd = float(budget[1])
        if not re.search(r"tool calling|function calling|tools", draft.objective, re.I):
            req.required_capabilities = [v for v in req.required_capabilities if v != "tool_calling"]
    if "local_inference" in req.required_tasks and not req.deployment_type:
        req.deployment_type = "local"
    items = catalog_items_from_db(db)
    catalog = {item.offering_id: item for item in items}
    latest = {}

    def evidence_for(node):
        cap = ALIASES.get(node.capability, node.capability)
        task = "coding_correctness" if cap == "coding" else cap
        if not node.benchmark_run_ids:
            if task not in ("text_classification", "coding_correctness", "structured_json_extraction", "information_extraction"):
                return {}
            if task not in latest:
                candidates = db.execute(select(BenchmarkRun.id, BenchmarkRun.summary_json).where(
                    BenchmarkRun.owner_id == owner, BenchmarkRun.status == BenchmarkRunStatus.COMPLETED,
                    BenchmarkRun.summary_json["task_category"].as_string() == task
                ).order_by(BenchmarkRun.completed_at.desc(), BenchmarkRun.id.desc()).limit(50))
                latest[task] = next((rid for rid, summary in candidates if matches_catalog(summary, catalog)), None)
            if not latest[task]:
                return {}
            node.benchmark_run_ids = [latest[task]]
        evidence = compatible_recommendation_evidence(db, owner, node.benchmark_run_ids, [cap])
        for rid in set(node.benchmark_run_ids):
            if not matches_catalog(db.get(BenchmarkRun, rid).summary_json, catalog):
                invalid("Use successful, catalog-matched, non-mock benchmark evidence.")
        return evidence

    result = plan(draft, req, items, evidence_for)
    check_content(result)
    return result


def owned(db, owner, workflow_id, lock=False):
    query = select(Workflow).where(Workflow.id == workflow_id, Workflow.owner_id == owner)
    workflow = db.scalar(query.with_for_update() if lock else query)
    if not workflow:
        raise APIError(404, "not_found", "Workflow not found.")
    return workflow


def save(db: Session, owner: int, draft: Draft, workflow_id=None):
    workflow = owned(db, owner, workflow_id, True) if workflow_id is not None else Workflow(owner_id=owner)
    report = analyze(db, owner, draft)
    if not report["selected"]:
        invalid("Resolve feasibility warnings before saving a version.")
    workflow.name = draft.name
    db.add(workflow)
    db.flush()
    last = db.scalar(select(func.max(WorkflowVersion.number)).where(WorkflowVersion.workflow_id == workflow.id))
    version = WorkflowVersion(workflow_id=workflow.id, number=(last or 0) + 1, report=report)
    db.add(version)
    db.flush()
    assignments = report["alternatives"][report["selected"]]["assignments"]
    for node in report["draft"]["nodes"]:
        db.add(WorkflowNode(version_id=version.id, key=node["key"], specification=node,
                            assignment=assignments[node["key"]]))
    db.flush()
    for edge in report["draft"]["edges"]:
        db.add(WorkflowEdge(version_id=version.id, **edge))
    db.commit()
    return {"workflow_id": workflow.id, "number": version.number, **report}


def snapshot(db, owner, workflow_id, number):
    owned(db, owner, workflow_id)
    version = db.scalar(select(WorkflowVersion).where(WorkflowVersion.workflow_id == workflow_id,
                                                       WorkflowVersion.number == number))
    if not version:
        raise APIError(404, "not_found", "Version not found.")
    return {"workflow_id": workflow_id, "number": number, **version.report}
