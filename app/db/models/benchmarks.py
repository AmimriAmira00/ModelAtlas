"""V5 benchmark definitions, immutable runs and durable database-backed jobs."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    Boolean, DateTime, Float, ForeignKey, Integer, String, Text,
    Index, UniqueConstraint, text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import BenchmarkEvaluation, BenchmarkRunStatus, BenchmarkTask
from app.db.base import Base, TimestampMixin, enum_column, json_column


class BenchmarkDefinition(Base, TimestampMixin):
    __tablename__ = "benchmark_definitions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    task_category: Mapped[BenchmarkTask] = mapped_column(enum_column(BenchmarkTask, "benchmark_task", nullable=False), nullable=False)
    dataset_name: Mapped[str] = mapped_column(String(160), nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(100), nullable=False)
    evaluation_method: Mapped[BenchmarkEvaluation] = mapped_column(enum_column(BenchmarkEvaluation, "benchmark_evaluation", nullable=False), nullable=False)
    prompt_template: Mapped[str] = mapped_column(Text, nullable=False)
    model_configurations_json: Mapped[Any] = mapped_column(json_column(), nullable=False)
    repetitions: Mapped[int] = mapped_column(Integer, nullable=False)
    max_execution_budget_usd: Mapped[float] = mapped_column(Float, nullable=False)
    max_total_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    max_requests: Mapped[int] = mapped_column(Integer, nullable=False)


class BenchmarkCase(Base, TimestampMixin):
    __tablename__ = "benchmark_cases"
    __table_args__ = (UniqueConstraint("benchmark_id", "case_number", name="uq_benchmark_case_number"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    benchmark_id: Mapped[int] = mapped_column(ForeignKey("benchmark_definitions.id", ondelete="CASCADE"), nullable=False, index=True)
    case_number: Mapped[int] = mapped_column(Integer, nullable=False)
    input_json: Mapped[Any] = mapped_column(json_column(), nullable=False)
    expected_output_json: Mapped[Any] = mapped_column(json_column(), nullable=False)
    evaluation_config_json: Mapped[Any] = mapped_column(json_column(), nullable=False, default=dict)


class BenchmarkRun(Base):
    """Immutable run configuration and aggregate output; private to its owner."""
    __tablename__ = "benchmark_runs"
    __table_args__ = (Index("ix_runs_owner_status", "owner_id", "status"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    benchmark_id: Mapped[int] = mapped_column(ForeignKey("benchmark_definitions.id", ondelete="RESTRICT"), nullable=False, index=True)
    config_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    configuration_json: Mapped[Any] = mapped_column(json_column(), nullable=False)
    dataset_snapshot_json: Mapped[Any] = mapped_column(json_column(), nullable=False)
    status: Mapped[BenchmarkRunStatus] = mapped_column(enum_column(BenchmarkRunStatus, "benchmark_run_status", nullable=False), nullable=False)
    total_cases: Mapped[int] = mapped_column(Integer, nullable=False)
    completed_cases: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_cost_usd: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    cost_estimate_known: Mapped[bool] = mapped_column(Boolean, nullable=False)
    max_execution_budget_usd: Mapped[float] = mapped_column(Float, nullable=False)
    max_total_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    max_requests: Mapped[int] = mapped_column(Integer, nullable=False)
    explicit_cost_confirmation: Mapped[bool] = mapped_column(Boolean, nullable=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    summary_json: Mapped[Optional[Any]] = mapped_column(json_column(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"), nullable=False, index=True)


class BenchmarkJob(Base, TimestampMixin):
    """Durable DB queue. A separate worker process claims rows using SKIP LOCKED."""
    __tablename__ = "benchmark_jobs"
    __table_args__ = (Index("ix_jobs_claim", "status", "available_at", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("benchmark_runs.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    status: Mapped[BenchmarkRunStatus] = mapped_column(enum_column(BenchmarkRunStatus, "benchmark_job_status", nullable=False), nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"), nullable=False, index=True)
    heartbeat_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    safe_error_code: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)


class BenchmarkResult(Base):
    """Immutable response/evaluation row. Provider error text and credentials are never stored."""
    __tablename__ = "benchmark_results"
    __table_args__ = (
        UniqueConstraint("run_id", "model_key", "case_number", "repetition", name="uq_benchmark_result_sample"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("benchmark_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    model_key: Mapped[str] = mapped_column(String(220), nullable=False)
    case_number: Mapped[int] = mapped_column(Integer, nullable=False)
    repetition: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    response_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    parsed_output_json: Mapped[Optional[Any]] = mapped_column(json_column(), nullable=True)
    metrics_json: Mapped[Any] = mapped_column(json_column(), nullable=False)
    input_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    estimated_cost_usd: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    error_code: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"), nullable=False, index=True)
