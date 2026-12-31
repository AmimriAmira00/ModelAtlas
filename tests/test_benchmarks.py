"""V5 deterministic benchmark evaluation, budget, ownership and worker tests."""
from __future__ import annotations

from fastapi.testclient import TestClient
from app.benchmarks.evaluation import aggregate_results, evaluate_response
from app.benchmarks.providers import DeterministicMockAdapter, GenerationRequest
from app.core.enums import BenchmarkEvaluation
from app.db.session import make_session_factory


def _auth(client: TestClient, email: str = "bench@example.com") -> dict[str, str]:
    response = client.post("/api/v1/auth/register", json={
        "email": email, "password": "StrongPass123!", "display_name": "Benchmark User",
    })
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _payload(**overrides):
    data = {
        "name": "Classification smoke test",
        "task_category": "text_classification",
        "dataset_name": "private-test-set",
        "dataset_version": "v1",
        "evaluation_method": "classification",
        "prompt_template": "Classify this: {{input}}",
        "models": [{
            "provider": "mock", "model": "echo",
            "parameters": {"temperature": 0, "max_output_tokens": 32},
        }],
        "cases": [
            {"input": "positive example", "expected_output": "positive example"},
            {"input": "negative example", "expected_output": "negative example"},
        ],
        "repetitions": 1,
        "max_execution_budget_usd": 0.25,
        "max_total_tokens": 1000,
        "max_requests": 10,
    }
    data.update(overrides)
    return data


def test_deterministic_evaluators_and_separate_execution_errors():
    metrics, parsed = evaluate_response(
        BenchmarkEvaluation.STRUCTURED_JSON, {"name": "Ada"},
        '{"name":"Ada"}', {"json_schema": {"type": "object", "required": ["name"]}},
    )
    assert metrics["correct"] is True
    assert metrics["json_valid"] == 1
    assert parsed == {"name": "Ada"}

    metrics, _ = evaluate_response(
        BenchmarkEvaluation.INFORMATION_EXTRACTION,
        {"city": "Paris", "country": "France"},
        '{"city":"Paris","country":"France","extra":"x"}',
    )
    assert metrics["precision"] == 2 / 3
    assert metrics["recall"] == 1
    assert metrics["f1"] == 0.8

    metrics, _ = evaluate_response(
        BenchmarkEvaluation.SAFE_CODE_CHECKS, {"required_substrings": ["return"], "forbidden_substrings": ["eval("]},
        "def f(): return 1",
    )
    assert metrics["safe_checks_passed"] == 1

    aggregate = aggregate_results([
        {"status": "success", "metrics": {"accuracy": 0.0}, "latency_ms": 10},
        {"status": "execution_error", "metrics": {}, "latency_ms": None},
    ], planned_samples=2)
    assert aggregate["accuracy"] == 0
    assert aggregate["execution_failures"] == 1
    assert aggregate["failure_rate"] == 0.5
    assert aggregate["mean_latency_ms"] == 10


def test_mock_adapter_is_deterministic_and_never_executes_input():
    adapter = DeterministicMockAdapter()
    request = GenerationRequest(
        provider="mock", model="echo",
        prompt="{{input}}", input_value="__import__('os').system('echo no')",
        parameters={}, timeout_seconds=1,
    )
    first = adapter.generate(request)
    second = adapter.generate(request)
    assert first.text == second.text == request.input_value


def test_definition_preflight_confirmation_worker_results_and_private_summary(
    client: TestClient, test_engine,
):
    auth = _auth(client)
    created = client.post("/api/v1/benchmarks", headers=auth, json=_payload())
    assert created.status_code == 201, created.text
    benchmark_id = created.json()["id"]

    estimate = client.post(f"/api/v1/benchmarks/{benchmark_id}/estimate", headers=auth)
    assert estimate.status_code == 200
    assert estimate.json()["cost_known"] is True
    assert estimate.json()["requests"] == 2
    assert estimate.json()["estimated_cost_usd"] == 0

    unconfirmed = client.post(
        f"/api/v1/benchmarks/{benchmark_id}/runs", headers=auth,
        json={"confirm_execution_and_budget": False},
    )
    assert unconfirmed.status_code == 409

    queued = client.post(
        f"/api/v1/benchmarks/{benchmark_id}/runs", headers=auth,
        json={"confirm_execution_and_budget": True},
    )
    assert queued.status_code == 202, queued.text
    run_id = queued.json()["id"]
    assert queued.json()["status"] == "queued"

    factory = make_session_factory(test_engine)
    from app.benchmarks.worker import run_one

    assert run_one(factory=factory) is True
    run = client.get(f"/api/v1/benchmarks/runs/{run_id}", headers=auth)
    assert run.status_code == 200
    assert run.json()["status"] == "completed"
    assert run.json()["completed_cases"] == 2
    assert run.json()["summary"]["models"]["mock:echo::"]["accuracy"] == 1
    assert run.json()["summary"]["dataset_hash"]

    # Community projection excludes private test contents, prompt, and raw response.
    published = client.post(f"/api/v1/benchmarks/runs/{run_id}/publish-community", headers=auth)
    assert published.status_code == 201, published.text
    assert published.json()["status"] == "pending"
    contributions = client.get("/api/v1/community/mine", headers=auth)
    assert contributions.status_code == 200
    public_candidate = next(c for c in contributions.json() if c["id"] == published.json()["contribution_id"])
    assert "positive example" not in public_candidate["description"]
    assert "Classify this" not in public_candidate["description"]
    assert run.json()["results"][0]["response_text"] == "positive example"

    other = _auth(client, "other@example.com")
    assert client.get(f"/api/v1/benchmarks/runs/{run_id}", headers=other).status_code == 404
    assert client.post(
        f"/api/v1/benchmarks/{benchmark_id}/runs", headers=other,
        json={"confirm_execution_and_budget": True},
    ).status_code == 404


def test_unknown_external_price_and_secret_like_dataset_fail_closed(client: TestClient, monkeypatch):
    auth = _auth(client, "budget@example.com")
    external = _payload(models=[{
        "provider": "gemini", "model": "gemini-test",
        "parameters": {"max_output_tokens": 32},
    }])
    response = client.post("/api/v1/benchmarks", headers=auth, json=external)
    assert response.status_code == 201, response.text
    run = client.post(
        f"/api/v1/benchmarks/{response.json()['id']}/runs", headers=auth,
        json={"confirm_execution_and_budget": True},
    )
    # No Gemini API key or price is present by default: no provider call is queued.
    assert run.status_code == 409
    assert run.json()["error"]["code"] in {"provider_not_configured", "cost_unknown"}

    secret = _payload(cases=[{
        "input": "api_key=sk-abcdefghijklmnopqrstuvwxyz",
        "expected_output": "redacted",
    }])
    rejected = client.post("/api/v1/benchmarks", headers=auth, json=secret)
    assert rejected.status_code == 400
    assert "sk-abcdefghijklmnopqrstuvwxyz" not in rejected.text


def test_queued_cancellation_and_bounded_retry(client: TestClient, test_engine):
    auth = _auth(client, "cancel@example.com")
    created = client.post("/api/v1/benchmarks", headers=auth, json=_payload())
    run_response = client.post(
        f"/api/v1/benchmarks/{created.json()['id']}/runs", headers=auth,
        json={"confirm_execution_and_budget": True, "use_cached_result": False},
    )
    run_id = run_response.json()["id"]
    cancelled = client.post(f"/api/v1/benchmarks/runs/{run_id}/cancel", headers=auth)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    assert client.get(f"/api/v1/benchmarks/runs/{run_id}", headers=auth).json()["status"] == "cancelled"

    retry_definition = _payload(models=[{
        "provider": "mock", "model": "retry-test",
        "parameters": {"max_output_tokens": 16, "mock_failure": "rate_limited"},
    }])
    retry_created = client.post("/api/v1/benchmarks", headers=auth, json=retry_definition)
    retry_queued = client.post(
        f"/api/v1/benchmarks/{retry_created.json()['id']}/runs", headers=auth,
        json={"confirm_execution_and_budget": True, "use_cached_result": False},
    )
    retry_id = retry_queued.json()["id"]
    factory = make_session_factory(test_engine)
    from app.benchmarks.worker import run_one

    assert run_one(factory=factory) is True
    retry_status = client.get(f"/api/v1/benchmarks/runs/{retry_id}", headers=auth).json()
    assert retry_status["status"] == "queued"
    assert retry_status["completed_cases"] == 0
