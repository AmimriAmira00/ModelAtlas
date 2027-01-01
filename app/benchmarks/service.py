"""Owner-scoped benchmark definition/run persistence and budget preflight."""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.community.security import assert_no_secrets
from app.core.config import Settings
from app.core.enums import BenchmarkRunStatus
from app.core.errors import APIError
from app.db.models import (
    BenchmarkCase, BenchmarkDefinition, BenchmarkJob, BenchmarkResult, BenchmarkRun,
    Offering, User,
)
from app.benchmarks.schemas import BenchmarkDefinitionCreate


def canonical_hash(value: Any) -> str:
    canonical = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _jsonable(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        return value.model_dump(mode="json")
    return value


def _estimate_input_tokens(prompt: str) -> int:
    # Conservative preflight heuristic. Actual adapter token counts replace it when supplied.
    return max(1, math.ceil(len(prompt.encode("utf-8")) / 3))


def _price_rates(provider: str, settings: Settings) -> tuple[float | None, float | None]:
    if provider in {"mock", "ollama"}:
        return 0.0, 0.0
    if provider == "gemini":
        return settings.gemini_input_price_per_million, settings.gemini_output_price_per_million
    if provider == "openai_compatible":
        return settings.openai_input_price_per_million, settings.openai_output_price_per_million
    return None, None


def definition_snapshot(db: Session, definition: BenchmarkDefinition) -> dict[str, Any]:
    cases = db.scalars(select(BenchmarkCase).where(
        BenchmarkCase.benchmark_id == definition.id
    ).order_by(BenchmarkCase.case_number)).all()
    return {
        "definition": {
            "id": definition.id, "name": definition.name, "task_category": definition.task_category.value,
            "dataset_name": definition.dataset_name, "dataset_version": definition.dataset_version,
            "evaluation_method": definition.evaluation_method.value,
            "prompt_template": definition.prompt_template,
            "models": definition.model_configurations_json,
            "repetitions": definition.repetitions,
            "max_execution_budget_usd": definition.max_execution_budget_usd,
            "max_total_tokens": definition.max_total_tokens,
            "max_requests": definition.max_requests,
        },
        "cases": [{
            "case_number": c.case_number, "input": c.input_json,
            "expected_output": c.expected_output_json,
            "evaluation_config": c.evaluation_config_json or {},
        } for c in cases],
    }


def estimate_definition(snapshot: dict[str, Any], settings: Settings) -> dict[str, Any]:
    definition = snapshot["definition"]
    cases = snapshot["cases"]
    repetitions = definition["repetitions"]
    requests = len(cases) * repetitions * len(definition["models"])
    tokens = 0
    total_cost = 0.0
    cost_known = True
    per_model = []
    for model in definition["models"]:
        prices = _price_rates(model["provider"], settings)
        if prices[0] is None or prices[1] is None:
            cost_known = False
        model_tokens = 0
        model_cost: float | None = 0.0 if prices[0] is not None and prices[1] is not None else None
        output_limit = model["parameters"]["max_output_tokens"]
        for case in cases:
            rendered = definition["prompt_template"].replace(
                "{{input}}", json.dumps(case["input"], ensure_ascii=False, sort_keys=True, default=str)
            )
            if "{{input}}" not in definition["prompt_template"]:
                rendered += "\n\nInput:\n" + json.dumps(case["input"], ensure_ascii=False, sort_keys=True, default=str)
            input_tokens = _estimate_input_tokens(rendered)
            estimated = input_tokens + output_limit
            model_tokens += estimated * repetitions
            if model_cost is not None:
                model_cost += repetitions * (
                    input_tokens * prices[0] / 1_000_000
                    + output_limit * prices[1] / 1_000_000
                )
        tokens += model_tokens
        if model_cost is None:
            total_cost = 0.0
        elif cost_known:
            total_cost += model_cost
        per_model.append({
            "provider": model["provider"], "model": model["model"],
            "estimated_tokens": model_tokens, "estimated_cost_usd": model_cost,
        })
    return {
        "requests": requests, "estimated_tokens": tokens,
        "estimated_cost_usd": round(total_cost, 8) if cost_known else None,
        "cost_known": cost_known, "per_model": per_model,
        "note": "Token estimates use a conservative byte heuristic; local infrastructure cost is not included.",
    }


def create_definition(db: Session, owner_id: int, payload: BenchmarkDefinitionCreate, settings: Settings) -> BenchmarkDefinition:
    if len(payload.cases) > settings.benchmark_max_cases:
        raise APIError(422, "case_limit", f"Maximum cases per benchmark is {settings.benchmark_max_cases}.")
    if payload.repetitions > settings.benchmark_max_repetitions:
        raise APIError(422, "repetition_limit", f"Maximum repetitions is {settings.benchmark_max_repetitions}.")
    if payload.max_execution_budget_usd > settings.benchmark_max_spend_usd:
        raise APIError(422, "budget_limit", "Benchmark budget exceeds the deployment spending ceiling.")
    if payload.max_requests > settings.benchmark_max_requests_per_run:
        raise APIError(422, "request_limit", "Benchmark request limit exceeds the deployment ceiling.")
    if payload.max_total_tokens > settings.benchmark_max_tokens_per_run:
        raise APIError(422, "token_limit", "Benchmark token limit exceeds the deployment ceiling.")

    data = payload.model_dump(mode="json")
    assert_no_secrets(data, label="benchmark definition or dataset")
    for model in payload.models:
        if model.offering_id is not None and not db.get(Offering, model.offering_id):
            raise APIError(404, "not_found", "Selected catalog offering not found.")
    definition = BenchmarkDefinition(
        owner_id=owner_id, name=payload.name.strip(), description=payload.description,
        task_category=payload.task_category, dataset_name=payload.dataset_name,
        dataset_version=payload.dataset_version, evaluation_method=payload.evaluation_method,
        prompt_template=payload.prompt_template,
        model_configurations_json=[m.model_dump(mode="json") for m in payload.models],
        repetitions=payload.repetitions,
        max_execution_budget_usd=payload.max_execution_budget_usd,
        max_total_tokens=payload.max_total_tokens, max_requests=payload.max_requests,
    )
    db.add(definition)
    db.flush()
    for index, case in enumerate(payload.cases, start=1):
        db.add(BenchmarkCase(
            benchmark_id=definition.id, case_number=index, input_json=case.input,
            expected_output_json=case.expected_output,
            evaluation_config_json=case.evaluation_config,
        ))
    db.commit()
    db.refresh(definition)
    return definition


def owned_definition(db: Session, owner_id: int, definition_id: int) -> BenchmarkDefinition:
    row = db.scalar(select(BenchmarkDefinition).where(
        BenchmarkDefinition.id == definition_id, BenchmarkDefinition.owner_id == owner_id
    ))
    if not row:
        raise APIError(404, "not_found", "Benchmark definition not found.")
    return row


def owned_run(db: Session, owner_id: int, run_id: int) -> BenchmarkRun:
    row = db.scalar(select(BenchmarkRun).where(BenchmarkRun.id == run_id, BenchmarkRun.owner_id == owner_id))
    if not row:
        raise APIError(404, "not_found", "Benchmark run not found.")
    return row


def start_run(db: Session, owner_id: int, definition: BenchmarkDefinition, confirm: bool, use_cache: bool, settings: Settings) -> tuple[BenchmarkRun, bool, dict[str, Any]]:
    if not settings.benchmarks_enabled:
        raise APIError(503, "benchmarks_disabled", "Benchmark execution is disabled on this deployment.")
    if not confirm:
        raise APIError(409, "confirmation_required", "Confirm this benchmark's requests and maximum budget before queuing it.")
    for model in definition.model_configurations_json:
        if (settings.environment.lower() in ("prod", "production") and model["provider"] != "mock"
                and owner_id not in settings.benchmark_external_users):
            raise APIError(403, "provider_disabled", "Only mock benchmarks are allowed for this account.")
        if model["provider"] == "gemini" and not settings.gemini_api_key:
            raise APIError(409, "provider_not_configured", "Gemini credentials must be configured in the server environment.")
        if model["provider"] == "openai_compatible":
            parsed = urlparse(settings.openai_compatible_base_url or "")
            if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
                raise APIError(409, "provider_not_configured", "Configure a valid OpenAI-compatible base URL in the server environment.")
            local = parsed.hostname in {"localhost", "127.0.0.1", "::1"} or parsed.hostname.endswith(".local")
            if not local and parsed.scheme != "https":
                raise APIError(409, "provider_not_configured", "External OpenAI-compatible endpoints must use HTTPS.")
            if not local and not settings.openai_api_key:
                raise APIError(409, "provider_not_configured", "External OpenAI-compatible endpoints require a server-side environment API key.")
    snapshot = definition_snapshot(db, definition)
    estimate = estimate_definition(snapshot, settings)
    if estimate["requests"] > min(definition.max_requests, settings.benchmark_max_requests_per_run):
        raise APIError(422, "request_limit", "Estimated requests exceed the configured request cap.")
    if estimate["estimated_tokens"] > min(definition.max_total_tokens, settings.benchmark_max_tokens_per_run):
        raise APIError(422, "token_limit", "Estimated token use exceeds the configured token cap.")
    if not estimate["cost_known"]:
        raise APIError(409, "cost_unknown", "Execution blocked: configure trusted per-token prices for every external provider before running.")
    budget = min(definition.max_execution_budget_usd, settings.benchmark_max_spend_usd)
    if estimate["estimated_cost_usd"] > budget:
        raise APIError(409, "budget_exceeded", "Estimated benchmark cost exceeds the confirmed maximum execution budget.")

    run_config = {
        **snapshot,
        "dataset_hash": canonical_hash(snapshot["cases"]),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "hardware": None,
        "region": None,
        "execution_limits": {
            "max_execution_budget_usd": budget,
            "max_total_tokens": min(definition.max_total_tokens, settings.benchmark_max_tokens_per_run),
            "max_requests": min(definition.max_requests, settings.benchmark_max_requests_per_run),
            "timeout_seconds": settings.benchmark_request_timeout_seconds,
        },
    }
    config_hash = canonical_hash({k: v for k, v in run_config.items() if k != "created_at"})
    if use_cache:
        cached = db.scalar(select(BenchmarkRun).where(
            BenchmarkRun.owner_id == owner_id,
            BenchmarkRun.config_hash == config_hash,
            BenchmarkRun.status == BenchmarkRunStatus.COMPLETED,
        ).order_by(BenchmarkRun.created_at.desc()))
        if cached:
            return cached, True, estimate

    db.scalar(select(User.id).where(User.id == owner_id).with_for_update())
    active = db.scalar(select(func.count()).select_from(BenchmarkRun).where(
        BenchmarkRun.owner_id == owner_id, BenchmarkRun.status.in_(["queued", "running"])))
    if active and active >= settings.benchmark_max_active_per_user:
        raise APIError(429, "queue_limit", "Finish or cancel an active benchmark before queuing another.")
    planned = estimate["requests"]
    run = BenchmarkRun(
        owner_id=owner_id, benchmark_id=definition.id, config_hash=config_hash,
        configuration_json=run_config, dataset_snapshot_json=snapshot["cases"],
        status=BenchmarkRunStatus.QUEUED, total_cases=planned, completed_cases=0,
        estimated_cost_usd=estimate["estimated_cost_usd"], cost_estimate_known=True,
        max_execution_budget_usd=budget,
        max_total_tokens=run_config["execution_limits"]["max_total_tokens"],
        max_requests=run_config["execution_limits"]["max_requests"],
        explicit_cost_confirmation=True,
    )
    db.add(run)
    db.flush()
    job = BenchmarkJob(
        run_id=run.id, status=BenchmarkRunStatus.QUEUED, attempts=0,
        max_attempts=settings.benchmark_max_job_attempts,
    )
    db.add(job)
    db.commit()
    db.refresh(run)
    return run, False, estimate


def result_rows(db: Session, run_id: int) -> list[BenchmarkResult]:
    return db.scalars(select(BenchmarkResult).where(BenchmarkResult.run_id == run_id).order_by(
        BenchmarkResult.model_key, BenchmarkResult.case_number, BenchmarkResult.repetition
    )).all()


def run_out(run: BenchmarkRun, *, include_configuration: bool = False) -> dict[str, Any]:
    result = {
        "id": run.id, "benchmark_id": run.benchmark_id, "status": run.status.value,
        "total_cases": run.total_cases, "completed_cases": run.completed_cases,
        "estimated_cost_usd": run.estimated_cost_usd, "cost_estimate_known": run.cost_estimate_known,
        "max_execution_budget_usd": run.max_execution_budget_usd,
        "started_at": run.started_at, "completed_at": run.completed_at,
        "cancelled_at": run.cancelled_at, "summary": run.summary_json,
        "created_at": run.created_at, "config_hash": run.config_hash,
    }
    if include_configuration:
        result["configuration"] = run.configuration_json
    return result


def compatible_recommendation_evidence(
    db: Session, owner_id: int, run_ids: list[int], required_tasks: list[str]
) -> dict[int, dict[str, Any]]:
    """Extract only same-task/dataset/prompt/evaluator measurements for catalog-linked offerings."""
    if not run_ids:
        return {}
    rows = db.scalars(select(BenchmarkRun).where(
        BenchmarkRun.owner_id == owner_id, BenchmarkRun.id.in_(set(run_ids))
    )).all()
    if len(rows) != len(set(run_ids)):
        raise APIError(404, "not_found", "One or more benchmark runs were not found.")
    if any(row.status != BenchmarkRunStatus.COMPLETED or not row.summary_json for row in rows):
        raise APIError(409, "benchmark_incomplete", "Only completed benchmark runs can inform recommendations.")

    task_aliases = {
        "text_classification": {"text_classification", "classification", "classify"},
        "structured_json_extraction": {"structured_json_extraction", "json_extraction", "structured_output"},
        "information_extraction": {"information_extraction", "entity_extraction", "ner"},
        "coding_correctness": {"coding_correctness", "coding", "code_generation"},
    }
    normalized_tasks = {str(task).strip().lower() for task in required_tasks}
    descriptors = []
    for row in rows:
        config = row.configuration_json
        definition = config["definition"]
        task = definition["task_category"]
        if not (normalized_tasks & task_aliases[task]):
            raise APIError(409, "incompatible_benchmark", "Benchmark task does not match the confirmed project requirements.")
        descriptors.append((
            task, config["dataset_hash"], definition["evaluation_method"],
            canonical_hash(definition["prompt_template"]),
        ))
    if len(set(descriptors)) != 1:
        raise APIError(
            409, "incomparable_benchmarks",
            "Benchmark evidence must use the same task, dataset snapshot, prompt template and evaluation method.",
        )

    aggregates: dict[int, list[dict[str, Any]]] = {}
    for row in rows:
        for model_result in row.summary_json["models"].values():
            offering_id = model_result.get("offering_id")
            if offering_id is None:
                continue
            aggregates.setdefault(int(offering_id), []).append({
                key: model_result.get(key) for key in (
                    "accuracy", "precision", "recall", "f1", "exact_match",
                    "json_valid", "schema_compliance", "safe_checks_passed",
                    "mean_latency_ms", "failure_rate", "estimated_cost_usd",
                    "successful_samples", "planned_samples",
                )
            } | {
                "run_id": row.id,
                "task_category": row.summary_json["task_category"],
                "dataset_hash": row.summary_json["dataset_hash"],
                "dataset_version": row.summary_json["dataset_version"],
                "evaluation_method": row.summary_json["evaluation_method"],
                "config_hash": row.config_hash,
            })
    result: dict[int, dict[str, Any]] = {}
    for offering_id, samples in aggregates.items():
        merged: dict[str, Any] = {}
        numeric_keys = (
            "accuracy", "precision", "recall", "f1", "exact_match",
            "json_valid", "schema_compliance", "safe_checks_passed",
            "mean_latency_ms", "failure_rate", "estimated_cost_usd",
        )
        for key in numeric_keys:
            present = [float(s[key]) for s in samples if s.get(key) is not None]
            merged[key] = sum(present) / len(present) if present else None
        merged.update({
            "run_id": samples[0]["run_id"],
            "run_ids": [s["run_id"] for s in samples],
            "task_category": samples[0]["task_category"],
            "dataset_hash": samples[0]["dataset_hash"],
            "dataset_version": samples[0]["dataset_version"],
            "evaluation_method": samples[0]["evaluation_method"],
            "config_hashes": [s["config_hash"] for s in samples],
            "provenance": "User-run deterministic benchmark; compatible task, dataset hash, prompt template and evaluator.",
        })
        result[offering_id] = merged
    return result
