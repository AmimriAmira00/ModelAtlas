"""Separate-process, DB-backed benchmark worker; run with ``python -m app.benchmarks.worker``."""
from __future__ import annotations

import json
import signal
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select

from app.benchmarks.evaluation import aggregate_results, evaluate_response
from app.benchmarks.providers import (
    GenerationRequest, ProviderFailure, adapters_from_settings,
)
from app.benchmarks.service import _estimate_input_tokens, _price_rates
from app.core.config import get_settings
from app.core.enums import BenchmarkRunStatus
from app.db.models import BenchmarkJob, BenchmarkResult, BenchmarkRun
from app.db.session import get_engine, make_session_factory
from app.projects.llm import redact_secrets

STOP = threading.Event()
_PROVIDER_LIMIT = threading.BoundedSemaphore(max(1, get_settings().benchmark_worker_concurrency))


def _redact_object(value: Any) -> Any:
    if isinstance(value, str):
        return redact_secrets(value)[0]
    if isinstance(value, list):
        return [_redact_object(v) for v in value]
    if isinstance(value, dict):
        return {str(k): _redact_object(v) for k, v in value.items()}
    return value


def claim_next_job(factory=None) -> int | None:
    factory = factory or make_session_factory(get_engine())
    now = datetime.now(timezone.utc)
    with factory() as db:
        statement = (
            select(BenchmarkJob)
            .where(BenchmarkJob.status == BenchmarkRunStatus.QUEUED, BenchmarkJob.available_at <= now)
            .order_by(BenchmarkJob.created_at, BenchmarkJob.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        job = db.scalar(statement)
        if not job:
            return None
        job.status = BenchmarkRunStatus.RUNNING
        job.attempts += 1
        job.heartbeat_at = now
        run = db.get(BenchmarkRun, job.run_id)
        if run and run.status == BenchmarkRunStatus.QUEUED:
            run.status = BenchmarkRunStatus.RUNNING
            run.started_at = now
        db.commit()
        return job.id


def recover_stale_jobs(factory=None) -> int:
    """Requeue jobs left running by a crashed worker without duplicating stored samples."""
    factory = factory or make_session_factory(get_engine())
    settings = get_settings()
    stale_before = datetime.now(timezone.utc) - timedelta(
        seconds=max(settings.benchmark_request_timeout_seconds * 2, 120)
    )
    failed_ids: list[int] = []
    recovered = 0
    with factory() as db:
        jobs = db.scalars(select(BenchmarkJob).where(
            BenchmarkJob.status == BenchmarkRunStatus.RUNNING,
            BenchmarkJob.heartbeat_at < stale_before,
        ).with_for_update(skip_locked=True)).all()
        for job in jobs:
            if job.attempts < job.max_attempts:
                job.status = BenchmarkRunStatus.QUEUED
                job.available_at = datetime.now(timezone.utc)
                job.safe_error_code = "worker_recovered"
                run = db.get(BenchmarkRun, job.run_id)
                if run:
                    run.status = BenchmarkRunStatus.QUEUED
                recovered += 1
            else:
                failed_ids.append(job.id)
        db.commit()
    for job_id in failed_ids:
        _finish(factory, job_id, BenchmarkRunStatus.FAILED, "worker_lost")
    return recovered


def _model_key(model: dict[str, Any]) -> str:
    return f"{model['provider']}:{model['model']}:{model.get('model_version') or ''}:{model.get('offering_id') or ''}"


def _finish(factory, job_id: int, status: BenchmarkRunStatus, error_code: str | None = None) -> None:
    with factory() as db:
        job = db.get(BenchmarkJob, job_id)
        if not job:
            return
        run = db.get(BenchmarkRun, job.run_id)
        if not run:
            return
        now = datetime.now(timezone.utc)
        job.status = status
        job.safe_error_code = error_code
        job.heartbeat_at = now
        run.status = status
        if status == BenchmarkRunStatus.CANCELLED:
            run.cancelled_at = now
        if status in {BenchmarkRunStatus.COMPLETED, BenchmarkRunStatus.FAILED, BenchmarkRunStatus.CANCELLED}:
            run.completed_at = now
        rows = db.scalars(select(BenchmarkResult).where(BenchmarkResult.run_id == run.id)).all()
        config = run.configuration_json
        models = config["definition"]["models"]
        expected_per_model = len(config["cases"]) * config["definition"]["repetitions"]
        model_summary = {}
        for model in models:
            key = _model_key(model)
            samples = [r for r in rows if r.model_key == key]
            model_summary[key] = {
                "provider": model["provider"], "model": model["model"],
                "model_version": model.get("model_version"), "offering_id": model.get("offering_id"),
                "parameters": model["parameters"],
                **aggregate_results([{
                    "status": r.status, "metrics": r.metrics_json,
                    "latency_ms": r.latency_ms, "input_tokens": r.input_tokens,
                    "output_tokens": r.output_tokens, "estimated_cost_usd": r.estimated_cost_usd,
                } for r in samples], expected_per_model),
            }
        run.summary_json = {
            "task_category": config["definition"]["task_category"],
            "dataset_name": config["definition"]["dataset_name"],
            "dataset_version": config["definition"]["dataset_version"],
            "dataset_hash": config["dataset_hash"],
            "evaluation_method": config["definition"]["evaluation_method"],
            "repetitions": config["definition"]["repetitions"],
            "models": model_summary,
            "provenance": {
                "config_hash": run.config_hash,
                "created_at": config["created_at"],
                "hardware": config.get("hardware"), "region": config.get("region"),
                "note": "Deterministic evaluation. No generated code was executed. Provider claims and subjective assessments are not ground truth.",
            },
            "stop_reason": error_code,
        }
        run.completed_cases = len(rows)
        db.commit()


def execute_job(job_id: int, factory=None, adapters=None) -> None:
    factory = factory or make_session_factory(get_engine())
    settings = get_settings()
    adapters = adapters or adapters_from_settings(settings)
    with factory() as db:
        job = db.get(BenchmarkJob, job_id)
        if not job:
            return
        run = db.get(BenchmarkRun, job.run_id)
        if not run:
            return
        config = run.configuration_json
        run_id = run.id
        if (settings.environment.lower() in ("production", "prod")
                and run.owner_id not in settings.benchmark_external_users
                and any(m["provider"] != "mock" for m in config["definition"]["models"])):
            _finish(factory, job_id, BenchmarkRunStatus.FAILED, "provider_disabled")
            return

    definition = config["definition"]
    cases = config["cases"]
    limit = config["execution_limits"]
    for model in definition["models"]:
        model_key = _model_key(model)
        adapter = adapters.get(model["provider"])
        if adapter is None:
            adapter_error = ProviderFailure("provider_not_configured")
        else:
            adapter_error = None
        for case in cases:
            for repetition in range(1, definition["repetitions"] + 1):
                if STOP.is_set():
                    _finish(factory, job_id, BenchmarkRunStatus.CANCELLED, "worker_shutdown")
                    return
                cancel_requested = False
                request_limit_reached = False
                with factory() as db:
                    job = db.get(BenchmarkJob, job_id)
                    run = db.get(BenchmarkRun, run_id)
                    if not job or not run:
                        return
                    if job.cancel_requested or job.status == BenchmarkRunStatus.CANCELLED:
                        cancel_requested = True
                    if cancel_requested:
                        existing = None
                    else:
                        existing = db.scalar(select(BenchmarkResult.id).where(
                            BenchmarkResult.run_id == run_id,
                            BenchmarkResult.model_key == model_key,
                            BenchmarkResult.case_number == case["case_number"],
                            BenchmarkResult.repetition == repetition,
                        ))
                    if cancel_requested:
                        rows = []
                    elif existing:
                        continue
                    else:
                        rows = db.scalars(select(BenchmarkResult).where(BenchmarkResult.run_id == run_id)).all()
                        request_count = len(rows)
                        reserved_tokens = sum((r.metrics_json or {}).get("limit_tokens_used", 0) for r in rows)
                        spent = sum(r.estimated_cost_usd or 0.0 for r in rows)
                        request_limit_reached = request_count >= limit["max_requests"]
                if cancel_requested:
                    _finish(factory, job_id, BenchmarkRunStatus.CANCELLED, "cancelled_by_owner")
                    return
                if request_limit_reached:
                    _finish(factory, job_id, BenchmarkRunStatus.FAILED, "request_limit_reached")
                    return

                input_value = case["input"]
                input_json = json.dumps(input_value, sort_keys=True, ensure_ascii=False, default=str)
                prompt = definition["prompt_template"]
                if "{{input}}" in prompt:
                    prompt = prompt.replace("{{input}}", input_json)
                else:
                    prompt += "\n\nInput:\n" + input_json
                estimated_input = _estimate_input_tokens(prompt)
                max_output = model["parameters"]["max_output_tokens"]
                reserve_tokens = estimated_input + max_output
                if reserved_tokens + reserve_tokens > limit["max_total_tokens"]:
                    _finish(factory, job_id, BenchmarkRunStatus.FAILED, "token_limit_reached")
                    return
                in_rate, out_rate = _price_rates(model["provider"], settings)
                if in_rate is None or out_rate is None:
                    _finish(factory, job_id, BenchmarkRunStatus.FAILED, "cost_configuration_missing")
                    return
                reserve_cost = estimated_input * in_rate / 1_000_000 + max_output * out_rate / 1_000_000
                if spent + reserve_cost > limit["max_execution_budget_usd"]:
                    _finish(factory, job_id, BenchmarkRunStatus.FAILED, "budget_limit_reached")
                    return
                if adapter_error:
                    failure = adapter_error
                    post_limit_error = None
                else:
                    generation_request = GenerationRequest(
                        provider=model["provider"], model=model["model"], model_version=model.get("model_version"),
                        prompt=prompt, input_value=input_value, parameters=model["parameters"],
                        timeout_seconds=limit["timeout_seconds"],
                    )
                    try:
                        with _PROVIDER_LIMIT:
                            response = adapter.generate(generation_request)
                        metrics, parsed = evaluate_response(
                            __import__("app.core.enums", fromlist=["BenchmarkEvaluation"]).BenchmarkEvaluation(
                                definition["evaluation_method"]
                            ),
                            case["expected_output"], response.text, case.get("evaluation_config"),
                        )
                        actual_in = response.input_tokens
                        actual_out = response.output_tokens
                        limit_tokens = (actual_in if actual_in is not None else estimated_input) + (
                            actual_out if actual_out is not None else max_output
                        )
                        billable_in = actual_in if actual_in is not None else estimated_input
                        billable_out = actual_out if actual_out is not None else max_output
                        cost = billable_in * in_rate / 1_000_000 + billable_out * out_rate / 1_000_000
                        if spent + cost > limit["max_execution_budget_usd"]:
                            post_limit_error = "budget_limit_reached"
                        elif reserved_tokens + limit_tokens > limit["max_total_tokens"]:
                            post_limit_error = "token_limit_reached"
                        else:
                            post_limit_error = None
                        row = BenchmarkResult(
                            run_id=run_id, model_key=model_key, case_number=case["case_number"],
                            repetition=repetition, status="success",
                            response_text=redact_secrets(response.text)[0],
                            parsed_output_json=_redact_object(parsed),
                            metrics_json=_redact_object({**metrics, "limit_tokens_used": limit_tokens}),
                            input_tokens=actual_in, output_tokens=actual_out,
                            latency_ms=response.latency_ms, estimated_cost_usd=cost,
                        )
                        failure = None
                    except ProviderFailure as exc:
                        failure = exc
                        post_limit_error = None
                    except Exception:
                        # Do not persist exception strings: they may contain request headers or keys.
                        failure = ProviderFailure("adapter_internal_error")
                        post_limit_error = None

                if failure:
                    with factory() as db:
                        job = db.get(BenchmarkJob, job_id)
                        if failure.retryable and job.attempts < job.max_attempts:
                            job.status = BenchmarkRunStatus.QUEUED
                            job.available_at = datetime.now(timezone.utc) + timedelta(seconds=min(2**job.attempts, 30))
                            job.safe_error_code = failure.code
                            run = db.get(BenchmarkRun, run_id)
                            run.status = BenchmarkRunStatus.QUEUED
                            db.commit()
                            return
                    row = BenchmarkResult(
                        run_id=run_id, model_key=model_key, case_number=case["case_number"],
                        repetition=repetition, status="execution_error",
                        metrics_json={"evaluation_status": "not_evaluated", "limit_tokens_used": 0},
                        error_code=failure.code,
                    )
                with factory() as db:
                    db.add(row)
                    run = db.get(BenchmarkRun, run_id)
                    run.completed_cases += 1
                    job = db.get(BenchmarkJob, job_id)
                    job.heartbeat_at = datetime.now(timezone.utc)
                    db.commit()
                if post_limit_error:
                    _finish(factory, job_id, BenchmarkRunStatus.FAILED, post_limit_error)
                    return

    _finish(factory, job_id, BenchmarkRunStatus.COMPLETED)


def run_one(factory=None, adapters=None) -> bool:
    job_id = claim_next_job(factory)
    if job_id is None:
        return False
    execute_job(job_id, factory, adapters)
    return True


def serve() -> None:
    from pathlib import Path
    from tempfile import gettempdir
    from app.discovery.refresh import safe_tick
    settings = get_settings()
    factory = make_session_factory(get_engine())
    heartbeat = Path(gettempdir()) / f"atlas-{settings.worker_role}.heartbeat"
    if settings.worker_role == "scheduler":
        while not STOP.is_set():
            safe_tick(factory)
            heartbeat.touch()
            STOP.wait(15)
        return
    adapters = adapters_from_settings(settings)
    recover_stale_jobs(factory)
    executor = ThreadPoolExecutor(max_workers=settings.benchmark_worker_concurrency)
    active: dict[Any, int] = {}
    last_recovery = time.monotonic()
    maintenance = ThreadPoolExecutor(max_workers=1)
    refresh, next_tick = None, 0
    while not STOP.is_set():
        heartbeat.touch()
        if settings.worker_role == "combined" and time.monotonic() >= next_tick and (refresh is None or refresh.done()):
            refresh = maintenance.submit(safe_tick, factory)
            next_tick = time.monotonic() + 15
        if time.monotonic() - last_recovery >= 30:
            recover_stale_jobs(factory)
            last_recovery = time.monotonic()
        for future, job_id in list(active.items()):
            if future.done():
                try:
                    future.result()
                except Exception:
                    with factory() as db:
                        job = db.get(BenchmarkJob, job_id)
                        if job:
                            if job.attempts < job.max_attempts:
                                job.status = BenchmarkRunStatus.QUEUED
                                job.available_at = datetime.now(timezone.utc) + timedelta(seconds=min(2**job.attempts, 30))
                                run = db.get(BenchmarkRun, job.run_id)
                                if run:
                                    run.status = BenchmarkRunStatus.QUEUED
                            else:
                                db.commit()
                                _finish(factory, job_id, BenchmarkRunStatus.FAILED, "worker_internal_error")
                                active.pop(future, None)
                                continue
                            db.commit()
                active.pop(future, None)
        while len(active) < settings.benchmark_worker_concurrency and not STOP.is_set():
            job_id = claim_next_job(factory)
            if job_id is None:
                break
            active[executor.submit(execute_job, job_id, factory, adapters)] = job_id
        time.sleep(0.25 if active else 1.0)
    executor.shutdown(wait=True, cancel_futures=False)
    maintenance.shutdown(wait=True)


def _shutdown(_signum, _frame):
    STOP.set()


if __name__ == "__main__":
    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)
    serve()
