"""Validated schemas for project inputs, profiles, scoring and recommendations."""
from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.enums import ProjectStatus, RecommendationMode, ScoringCriterion, RequirementOrigin


class Requirements(BaseModel):
    """Structured project requirements. Unknown values stay None/empty."""
    model_config = ConfigDict(extra="forbid")

    objectives: Optional[str] = Field(default=None, max_length=4000)
    tech_stack: list[str] = Field(default_factory=list)
    features: list[str] = Field(default_factory=list)
    required_tasks: list[str] = Field(default_factory=list)
    input_modalities: list[str] = Field(default_factory=list)
    output_modalities: list[str] = Field(default_factory=list)
    programming_languages: list[str] = Field(default_factory=list)
    existing_integrations: list[str] = Field(default_factory=list)
    deployment_type: Optional[str] = Field(default=None, description="cloud, local, hybrid or offline")
    monthly_budget_usd: Optional[float] = Field(default=None, ge=0)
    zero_api_budget: Optional[bool] = None
    data_may_leave_local: Optional[bool] = None
    hardware_limitations: Optional[str] = Field(default=None, max_length=1000)
    expected_request_volume: Optional[int] = Field(default=None, ge=1)
    latency_requirement: Optional[str] = Field(default=None, max_length=1000)
    priority: Optional[str] = Field(default=None, description="quality, cost, speed, privacy or reliability")
    supported_human_languages: list[str] = Field(default_factory=list)
    required_capabilities: list[str] = Field(default_factory=list)
    license_requirements: list[str] = Field(default_factory=list)
    provider_preferences: list[str] = Field(default_factory=list)

    @field_validator("deployment_type")
    @classmethod
    def check_deployment(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip().lower()
        if v not in {"cloud", "local", "hybrid", "offline"}:
            raise ValueError("deployment_type must be cloud, local, hybrid or offline.")
        return v

    @field_validator("priority")
    @classmethod
    def check_priority(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip().lower()
        if v not in {"quality", "cost", "speed", "privacy", "reliability"}:
            raise ValueError("priority must be quality, cost, speed, privacy or reliability.")
        return v


class EvidenceItem(BaseModel):
    field: str
    value: Any
    origin: RequirementOrigin
    line: int = Field(ge=1)
    section: Optional[str] = None
    snippet: str = Field(max_length=400)
    pattern: Optional[str] = None


class ClarificationQuestion(BaseModel):
    field: str
    question: str
    reason: str
    suggested_options: list[str] = Field(default_factory=list)
    severity: str = "essential"


class ExtractionResult(BaseModel):
    requirements: Requirements
    evidence: list[EvidenceItem] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    clarifications: list[ClarificationQuestion] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=4000)


class ProjectUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=4000)


class ProjectOut(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    status: ProjectStatus
    created_at: Any
    updated_at: Any
    archived_at: Optional[Any] = None
    latest_profile_version: int = 0
    recommendation_count: int = 0


class ProfileOut(BaseModel):
    id: int
    project_id: int
    version: int
    source: RequirementOrigin
    confirmed: bool
    requirements: Requirements
    missing: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    clarifications: list[ClarificationQuestion] = Field(default_factory=list)
    extraction_version: Optional[str] = None
    created_at: Any


class UsageAssumptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    input_tokens_per_request: int = Field(default=1000, ge=1, le=10_000_000)
    output_tokens_per_request: int = Field(default=500, ge=0, le=10_000_000)
    requests_per_month: int = Field(default=10_000, ge=1, le=1_000_000_000)
    retry_rate: float = Field(default=0.0, ge=0, le=1)
    infrastructure_cost_usd: float = Field(default=0.0, ge=0, le=10_000_000)


class Weights(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quality: float = Field(default=0.30, ge=0, le=1)
    cost: float = Field(default=0.20, ge=0, le=1)
    latency: float = Field(default=0.15, ge=0, le=1)
    reliability: float = Field(default=0.20, ge=0, le=1)
    integration_effort: float = Field(default=0.15, ge=0, le=1)

    @model_validator(mode="after")
    def sum_to_one(self) -> "Weights":
        total = sum(getattr(self, c.value) for c in ScoringCriterion)
        if abs(total - 1.0) > 1e-6:
            raise ValueError("Weights must be nonnegative and sum to exactly 1.")
        return self


class RecommendationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: RecommendationMode = RecommendationMode.BALANCED
    weights: Optional[Weights] = None
    usage: UsageAssumptions = Field(default_factory=UsageAssumptions)
    confirm_requirements: bool = False
    use_ai_assisted: bool = False
    consent_to_external: bool = False
    ai_provider: Optional[str] = None
    benchmark_run_ids: list[int] = Field(default_factory=list, max_length=10)


class CostEstimateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    offering_id: int = Field(ge=1)
    usage: UsageAssumptions = Field(default_factory=UsageAssumptions)


class ClarificationAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answers: dict[str, Any]
    confirm: bool = True
