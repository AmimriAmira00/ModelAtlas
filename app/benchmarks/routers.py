"""Authenticated benchmark definition, budget, run and result APIs."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.benchmarks.schemas import BenchmarkDefinitionCreate, StartRunInput
from app.benchmarks.service import (
    definition_snapshot, estimate_definition, owned_definition, owned_run,
    result_rows, run_out, start_run,
)
from app.community.security import assert_no_secrets, clean_text
from app.core.config import get_settings
from app.core.enums import BenchmarkRunStatus, CommunityStatus, CommunityVerification, ContributionKind
from app.core.errors import APIError
from app.db.models import (
    BenchmarkCase, BenchmarkDefinition, BenchmarkJob, BenchmarkRun,
    Contribution, ContributionRevision, User,
)
from app.db.session import get_db

router = APIRouter(prefix="/api/v1/benchmarks", tags=["benchmarks"])


def _definition_out(db: Session, row: BenchmarkDefinition, *, with_cases: bool = False) -> dict[str, Any]:
    result = {
        "id": row.id, "name": row.name, "description": row.description,
        "task_category": row.task_category.value, "dataset_name": row.dataset_name,
        "dataset_version": row.dataset_version, "evaluation_method": row.evaluation_method.value,
        "models": row.model_configurations_json, "repetitions": row.repetitions,
        "max_execution_budget_usd": row.max_execution_budget_usd,
        "max_total_tokens": row.max_total_tokens, "max_requests": row.max_requests,
        "created_at": row.created_at, "updated_at": row.updated_at,
    }
    if with_cases:
        result["prompt_template"] = row.prompt_template
        result["cases"] = [{
            "case_number": case.case_number, "input": case.input_json,
            "expected_output": case.expected_output_json,
            "evaluation_config": case.evaluation_config_json or {},
        } for case in db.scalars(select(BenchmarkCase).where(
            BenchmarkCase.benchmark_id == row.id
        ).order_by(BenchmarkCase.case_number)).all()]
    return result


@router.get("")
def list_benchmarks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(BenchmarkDefinition).where(
        BenchmarkDefinition.owner_id == user.id
    ).order_by(BenchmarkDefinition.updated_at.desc())).all()
    return [_definition_out(db, row) for row in rows]


@router.post("", status_code=201)
def create_benchmark(payload: BenchmarkDefinitionCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from app.benchmarks.service import create_definition

    row = create_definition(db, user.id, payload, get_settings())
    return _definition_out(db, row, with_cases=True)


@router.get("/{benchmark_id}")
def get_benchmark(benchmark_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _definition_out(db, owned_definition(db, user.id, benchmark_id), with_cases=True)


@router.post("/{benchmark_id}/estimate")
def estimate_benchmark(benchmark_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    definition = owned_definition(db, user.id, benchmark_id)
    estimate = estimate_definition(definition_snapshot(db, definition), get_settings())
    return {
        **estimate,
        "budget_usd": min(definition.max_execution_budget_usd, get_settings().benchmark_max_spend_usd),
        "execution_allowed": estimate["cost_known"] and estimate["requests"] <= definition.max_requests
        and estimate["estimated_tokens"] <= definition.max_total_tokens
        and estimate["estimated_cost_usd"] <= definition.max_execution_budget_usd,
        "note": estimate["note"],
    }


@router.get("/{benchmark_id}/runs")
def list_runs(benchmark_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    definition = owned_definition(db, user.id, benchmark_id)
    rows = db.scalars(select(BenchmarkRun).where(
        BenchmarkRun.owner_id == user.id, BenchmarkRun.benchmark_id == definition.id
    ).order_by(BenchmarkRun.created_at.desc())).all()
    return [run_out(row) for row in rows]


@router.post("/{benchmark_id}/runs", status_code=202)
def enqueue_run(benchmark_id: int, payload: StartRunInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    definition = owned_definition(db, user.id, benchmark_id)
    run, cached, estimate = start_run(
        db, user.id, definition, payload.confirm_execution_and_budget,
        payload.use_cached_result, get_settings(),
    )
    return {
        **run_out(run), "cached": cached, "estimate": estimate,
        "worker_command": "python -m app.benchmarks.worker",
    }


@router.get("/runs/{run_id}")
def get_run(run_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    run = owned_run(db, user.id, run_id)
    rows = result_rows(db, run.id)
    return {
        **run_out(run, include_configuration=True),
        "results": [{
            "id": r.id, "model_key": r.model_key, "case_number": r.case_number,
            "repetition": r.repetition, "status": r.status, "response_text": r.response_text,
            "parsed_output": r.parsed_output_json, "metrics": r.metrics_json,
            "input_tokens": r.input_tokens, "output_tokens": r.output_tokens,
            "latency_ms": r.latency_ms, "estimated_cost_usd": r.estimated_cost_usd,
            "error_code": r.error_code, "created_at": r.created_at,
        } for r in rows],
    }


@router.post("/runs/{run_id}/cancel")
def cancel_run(run_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    run = owned_run(db, user.id, run_id)
    if run.status in {BenchmarkRunStatus.COMPLETED, BenchmarkRunStatus.FAILED, BenchmarkRunStatus.CANCELLED}:
        return {"id": run.id, "status": run.status.value, "cancelled": False}
    job = db.scalar(select(BenchmarkJob).where(BenchmarkJob.run_id == run.id))
    if job:
        job.cancel_requested = True
        if job.status == BenchmarkRunStatus.QUEUED:
            job.status = BenchmarkRunStatus.CANCELLED
            run.status = BenchmarkRunStatus.CANCELLED
            run.cancelled_at = datetime.now(timezone.utc)
            run.completed_at = run.cancelled_at
    db.commit()
    return {"id": run.id, "status": run.status.value, "cancelled": True}


@router.post("/runs/{run_id}/publish-community", status_code=201)
def publish_summary(run_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    run = owned_run(db, user.id, run_id)
    if run.status != BenchmarkRunStatus.COMPLETED or not run.summary_json:
        raise APIError(409, "run_incomplete", "Only completed runs can publish summaries.")
    summary = run.summary_json
    # Deliberate allowlist: no prompt, test input, expected output, dataset contents, model
    # parameters, error details, project identifiers, credentials or raw generations.
    safe_rows = []
    for number, model in enumerate(summary["models"].values(), 1):
        metrics_line = (
            "accuracy={accuracy}, precision={precision}, recall={recall}, f1={f1}, "
            "exact_match={exact_match}, json_valid={json_valid}, schema_compliance={schema_compliance}, "
            "mean_latency_ms={mean_latency_ms}, mean_input_tokens={mean_input_tokens}, "
            "mean_output_tokens={mean_output_tokens}, estimated_cost_usd={estimated_cost_usd}, "
            "failure_rate={failure_rate}, execution_failures={execution_failures}."
        ).format(
            accuracy=model.get("accuracy"), precision=model.get("precision"),
            recall=model.get("recall"), f1=model.get("f1"),
            exact_match=model.get("exact_match"), json_valid=model.get("json_valid"),
            schema_compliance=model.get("schema_compliance"),
            mean_latency_ms=model.get("mean_latency_ms"),
            mean_input_tokens=model.get("mean_input_tokens"),
            mean_output_tokens=model.get("mean_output_tokens"),
            estimated_cost_usd=model.get("estimated_cost_usd"),
            failure_rate=model.get("failure_rate"),
            execution_failures=model.get("execution_failures"),
        )
        # Model aliases and version strings are user-supplied and can identify a private project.
        label = f"offering #{model['offering_id']}" if model.get("offering_id") else f"candidate {number}"
        safe_rows.append(f"{model['provider']} / {label}: {metrics_line}")
    title = clean_text(f"Benchmark summary: {summary['task_category']}", required=True)
    description = clean_text(
        "Sanitized benchmark aggregate; no prompts or private dataset contents are included.\n"
        f"Task: {summary['task_category']}. Evaluation: {summary['evaluation_method']}.\n"
        "Dataset identity is withheld.\n"
        + "\n".join(safe_rows),
        required=True,
    )
    assert_no_secrets(description, label="public benchmark summary")
    contribution = Contribution(
        owner_id=user.id, kind=ContributionKind.PROJECT_EXPERIENCE,
        status=CommunityStatus.PENDING, verification_status=CommunityVerification.UNVERIFIED,
        title=title, description=description,
        category_slugs_json=[], tags_json=["benchmark-summary", summary["task_category"]],
        observed_at=datetime.now(timezone.utc).date(),
    )
    db.add(contribution)
    db.flush()
    db.add(ContributionRevision(
        contribution_id=contribution.id, editor_id=user.id, revision_number=1,
        snapshot_json={
            "kind": contribution.kind.value, "title": contribution.title,
            "description": contribution.description, "benchmark_run_id": run.id,
            "config_hash": run.config_hash,
        },
        reason="Sanitized benchmark aggregate submitted for community moderation.",
    ))
    db.commit()
    return {
        "contribution_id": contribution.id, "status": "pending",
        "note": "Sanitized aggregate submitted for moderation; prompts, cases and project data were excluded.",
    }
