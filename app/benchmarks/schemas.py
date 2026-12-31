from __future__ import annotations

import json
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.enums import BenchmarkEvaluation, BenchmarkTask


class ModelParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    temperature: float = Field(default=0, ge=0, le=2)
    top_p: float = Field(default=1, gt=0, le=1)
    max_output_tokens: int = Field(default=512, ge=1, le=8192)
    seed: Optional[int] = Field(default=None, ge=0, le=2**31 - 1)
    mock_response: Optional[str] = Field(default=None, max_length=8000)
    mock_response_by_input: dict[str, str] = Field(default_factory=dict)
    mock_failure: Optional[str] = None

    @field_validator("mock_failure")
    @classmethod
    def valid_mock_failure(cls, value: str | None) -> str | None:
        if value is not None and value not in {"rate_limited", "provider_unavailable", "provider_timeout"}:
            raise ValueError("Unsupported deterministic mock failure.")
        return value

    @field_validator("mock_response_by_input")
    @classmethod
    def bound_mock_responses(cls, value: dict[str, str]) -> dict[str, str]:
        if len(value) > 100 or sum(len(key) + len(response) for key, response in value.items()) > 32_000:
            raise ValueError("Mock response mappings are limited to 100 entries and 32 KB.")
        return value


class SelectedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str = Field(min_length=1, max_length=32)
    model: str = Field(min_length=1, max_length=180)
    model_version: Optional[str] = Field(default=None, max_length=120)
    offering_id: Optional[int] = Field(default=None, ge=1)
    parameters: ModelParameters = Field(default_factory=ModelParameters)

    @field_validator("provider")
    @classmethod
    def valid_provider(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in {"mock", "ollama", "gemini", "openai_compatible"}:
            raise ValueError("Provider must be mock, ollama, gemini or openai_compatible.")
        return value

    @field_validator("model")
    @classmethod
    def clean_model_name(cls, value: str) -> str:
        value = value.strip()
        if not value or any(x in value for x in ("\n", "\r", "\x00")):
            raise ValueError("Model name must be a single non-empty line.")
        return value

    @model_validator(mode="after")
    def mock_settings_only(self):
        params = self.parameters
        if self.provider != "mock" and (params.mock_response is not None or params.mock_response_by_input or params.mock_failure):
            raise ValueError("Mock response/failure controls are valid only for the mock provider.")
        return self


class BenchmarkCaseInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    input: Any
    expected_output: Any
    evaluation_config: dict[str, Any] = Field(default_factory=dict)

    @field_validator("evaluation_config")
    @classmethod
    def safe_check_config(cls, value: dict[str, Any]) -> dict[str, Any]:
        allowed = {"required_substrings", "forbidden_substrings", "json_schema"}
        if set(value) - allowed:
            raise ValueError("Unsupported evaluation configuration.")
        if len(json.dumps(value, ensure_ascii=False, default=str)) > 16_000:
            raise ValueError("Evaluation configuration exceeds 16 KB.")
        return value


class BenchmarkDefinitionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=3, max_length=160)
    description: Optional[str] = Field(default=None, max_length=2000)
    task_category: BenchmarkTask
    dataset_name: str = Field(min_length=1, max_length=160)
    dataset_version: str = Field(min_length=1, max_length=100)
    evaluation_method: BenchmarkEvaluation
    prompt_template: str = Field(min_length=1, max_length=6000)
    models: list[SelectedModel] = Field(min_length=1, max_length=8)
    cases: list[BenchmarkCaseInput] = Field(min_length=1, max_length=100)
    repetitions: int = Field(default=1, ge=1, le=10)
    max_execution_budget_usd: float = Field(gt=0, le=1000)
    max_total_tokens: int = Field(default=100_000, ge=100, le=10_000_000)
    max_requests: int = Field(default=100, ge=1, le=10000)

    @model_validator(mode="after")
    def task_evaluation_pair(self):
        expected = {
            BenchmarkTask.TEXT_CLASSIFICATION: BenchmarkEvaluation.CLASSIFICATION,
            BenchmarkTask.STRUCTURED_JSON_EXTRACTION: BenchmarkEvaluation.STRUCTURED_JSON,
            BenchmarkTask.INFORMATION_EXTRACTION: BenchmarkEvaluation.INFORMATION_EXTRACTION,
            BenchmarkTask.CODING_CORRECTNESS: BenchmarkEvaluation.SAFE_CODE_CHECKS,
        }
        if expected[self.task_category] != self.evaluation_method:
            raise ValueError("Evaluation method must match the selected task category.")
        keys = [(m.provider, m.model, m.offering_id) for m in self.models]
        if len(keys) != len(set(keys)):
            raise ValueError("Selected models must be unique.")
        if sum(len(str(c.input)) + len(str(c.expected_output)) for c in self.cases) > 1_000_000:
            raise ValueError("Serialized benchmark dataset exceeds 1 MB.")
        if self.task_category == BenchmarkTask.CODING_CORRECTNESS:
            # These are data-only source checks. No eval, shell, imports, or subprocess execution.
            for case in self.cases:
                if not isinstance(case.expected_output, (str, dict)):
                    raise ValueError("Coding checks require expected source text or a safe-check object.")
        return self


class StartRunInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm_execution_and_budget: bool = False
    use_cached_result: bool = True


class BenchmarkRunOut(BaseModel):
    id: int
    benchmark_id: int
    status: str
    total_cases: int
    completed_cases: int
    estimated_cost_usd: Optional[float]
    cost_estimate_known: bool
    summary: Optional[dict[str, Any]]
    created_at: str

