"""V3 Intelligent Project Advisor: deterministic core and private API tests."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.core.enums import RecommendationMode, RequirementOrigin, ScoringCriterion
from app.projects.analysis import extract_requirements, parse_markdown
from app.projects.engine import (
    CatalogItem, catalog_items_from_db, estimate_cost, hard_constraints,
    normalize_metrics, recommend, resolve_weights, score_candidate,
)
from app.projects.llm import redact_secrets
from app.projects.schemas import Requirements, UsageAssumptions, Weights
from tests.fixtures import build_fixture_catalog

SAMPLE_README = """# Offline Notes Assistant

## Objective
This project is a local-first note-taking assistant with semantic search over personal notes.

## Tech Stack
Built with Python, FastAPI and React. Uses Ollama and SQLite.

## Features
- Ask questions about my notes
- Semantic search across documents

## Deployment and Privacy
Must work offline. User data must not leave the local environment.

## Hardware
16 GB RAM, CPU only, no GPU.

## Budget
Zero API budget.

## Volume
10000 requests per month.

## Latency
Low latency is important.
"""


def _item(**overrides) -> CatalogItem:
    defaults = dict(
        offering_id=1, offering_slug="test-offering", provider_id=1, provider_name="Test Cloud",
        model_id=1, model_name="Test Model", model_version="v1", deployment_type="cloud",
        availability_status="available", input_price_per_million=1.0, output_price_per_million=2.0,
        pricing_unit="per_1M_tokens", currency="USD", free_tier_available=False, free_tier_type=None,
        context_window=32000, hardware_requirements=None, license_name="Apache-2.0",
        capabilities=("large_language_models", "tool_calling"),
        input_modalities=("text",), output_modalities=("text",),
        documentation_url="https://example.com/docs", pricing_url=None,
        latency_ms=None, uptime_percent=None, integration_effort=None, quality_index=None,
        source_verified=True, source_count=1,
    )
    defaults.update(overrides)
    return CatalogItem(**defaults)


# --- Parsing and extraction ---
def test_parse_markdown_preserves_line_numbers_and_ignores_code():
    text = "# Heading\n\nSome text\n\n```python\napi_key = 'sk-secret1234567890123456'\n```\n<!-- ignored -->\nLast line\n"
    lines = parse_markdown(text)
    assert [(l.line, l.section) for l in lines] == [(1, "Heading"), (3, "Heading"), (9, "Heading")]
    assert all("sk-secret" not in l.text and "ignored" not in l.text for l in lines)


def test_extract_requirements_evidence_and_explicit_vs_inferred():
    result = extract_requirements(SAMPLE_README)
    req = result.requirements
    assert req.objectives is not None and "note-taking" in req.objectives
    assert "Python" in req.tech_stack and "React" in req.tech_stack
    assert "large_language_models" in req.required_tasks and "embeddings" in req.required_tasks
    assert req.deployment_type == "offline"
    assert req.data_may_leave_local is False
    assert req.zero_api_budget is True and req.monthly_budget_usd == 0
    assert req.expected_request_volume == 10000
    assert "16 GB RAM" in (req.hardware_limitations or "")
    assert result.evidence
    assert all(1 <= e.line <= len(SAMPLE_README.splitlines()) for e in result.evidence)
    assert any(e.origin == RequirementOrigin.EXPLICIT for e in result.evidence)
    assert any(e.origin == RequirementOrigin.INFERRED for e in result.evidence)
    assert result.contradictions == []
    assert any(q.field == "supported_human_languages" for q in result.clarifications)


def test_missing_and_contradictory_information_detection():
    result = extract_requirements("# Empty Project\n\nWe build a tool.\n")
    assert "objectives" in result.missing
    assert "deployment_type" in result.missing
    assert "monthly_budget_usd" in result.missing
    assert "data_may_leave_local" in result.missing
    assert len(result.clarifications) >= 4

    conflict = extract_requirements(
        "# Conflict\n\nMust work offline.\n\nData may leave cloud environment; cloud deployment on AWS.\n"
    )
    assert conflict.contradictions


def test_secret_redaction_before_external_requests():
    text = "Use api_key=sk-abcdefghijklmnopqrstuvwxyz and postgres://user:pass@host/db"
    redacted, names = redact_secrets(text)
    assert "sk-abcdefghijklmnopqrstuvwxyz" not in redacted
    assert "postgres://user:pass@host/db" not in redacted
    assert names


def test_operation_without_llm_uses_deterministic_pipeline(monkeypatch):
    monkeypatch.setenv("ENABLE_AI_ANALYSIS", "false")
    from app.projects.llm import get_provider
    assert get_provider("gemini", consent_to_external=True) is None
    result = extract_requirements(SAMPLE_README)
    assert result.requirements.deployment_type == "offline"


# --- Weights, constraints, ranking, coverage ---
def test_weight_validation_nonnegative_and_sum_one():
    assert sum(Weights().model_dump().values()) == pytest.approx(1.0)
    with pytest.raises(ValidationError):
        Weights(quality=0.5, cost=0.4)
    with pytest.raises(ValidationError):
        Weights(quality=-0.1, cost=0.6, latency=0.5)
    for mode in RecommendationMode:
        w = resolve_weights(mode)
        assert all(v >= 0 for v in w.model_dump().values())
        assert sum(w.model_dump().values()) == pytest.approx(1.0)


def test_hard_constraints_block_high_scores():
    req = Requirements(deployment_type="local", data_may_leave_local=False, zero_api_budget=True)
    cloud = _item(input_price_per_million=0.0, output_price_per_million=0.0, quality_index=1.0, free_tier_available=True)
    reasons = hard_constraints(req, cloud, RecommendationMode.LOCAL_ONLY)
    assert len(reasons) >= 2
    assert any("offline/local-only" in r or "Local deployment" in r for r in reasons)
    assert any("privacy" in r.lower() for r in reasons)

    local = _item(offering_id=2, deployment_type="local", hardware_requirements="32 GB VRAM")
    assert hard_constraints(Requirements(hardware_limitations="8 GB VRAM"), local, RecommendationMode.BALANCED)


def test_missing_metrics_reported_and_no_fabrication():
    items = [
        _item(offering_id=1, input_price_per_million=0.1, output_price_per_million=0.2),
        _item(offering_id=2, input_price_per_million=1.0, output_price_per_million=2.0, latency_ms=120, quality_index=0.9),
    ]
    norm = normalize_metrics(items)
    assert norm[1]["latency"] is None and norm[1]["quality"] is None
    assert norm[2]["latency"] is not None and 0 <= norm[2]["latency"] <= 1
    scored = score_candidate(items[0], norm[1], Weights())
    assert scored["evidence_coverage"]["ratio"] == pytest.approx(0.2)
    assert scored["evidence_coverage"]["uncertainty"] == "high"
    assert "latency" in scored["evidence_coverage"]["missing_criteria"]


def test_deterministic_ranking_and_stable_ties():
    req = Requirements()
    usage = UsageAssumptions()
    items = [
        _item(offering_id=7, input_price_per_million=1.0, output_price_per_million=1.0),
        _item(offering_id=3, input_price_per_million=1.0, output_price_per_million=1.0),
        _item(offering_id=5, input_price_per_million=0.1, output_price_per_million=0.2),
    ]
    r1 = recommend(items, req, RecommendationMode.QUALITY_FIRST, usage)
    r2 = recommend(list(reversed(items)), req, RecommendationMode.QUALITY_FIRST, usage)
    assert [c["offering_id"] for c in r1["candidates"]] == [c["offering_id"] for c in r2["candidates"]]
    assert r1["catalog_snapshot"] == r2["catalog_snapshot"]
    # Equal scores on identical items are broken by deterministic offering_id.
    tied = [c["offering_id"] for c in r1["candidates"] if c["score"] == r1["candidates"][0]["score"]]
    assert tied == sorted(tied)


def test_compatible_benchmark_evidence_is_explicit_and_unmeasured_candidates_stay_unknown():
    items = [_item(offering_id=7), _item(offering_id=3)]
    evidence = {
        7: {
            "run_id": 42, "task_category": "text_classification",
            "dataset_hash": "a" * 64, "mean_latency_ms": 80.0,
            "f1": 0.95, "failure_rate": 0.0,
        },
    }
    result = recommend(
        items, Requirements(), RecommendationMode.QUALITY_FIRST, UsageAssumptions(),
        benchmark_evidence=evidence,
    )
    candidate = next(c for c in result["candidates"] if c["offering_id"] == 7)
    untested = next(c for c in result["candidates"] if c["offering_id"] == 3)
    assert candidate["benchmark_evidence"]["run_id"] == 42
    assert "benchmark evidence" in " ".join(candidate["advantages"]).lower()
    assert candidate["criteria_scores"]["quality"] == pytest.approx(0.95)
    assert untested["benchmark_evidence"] is None
    assert untested["criteria_scores"]["quality"] is None
    assert result["summary"]["benchmark_evidence"]["run_ids"] == [42]


def test_cost_formula_and_unknown_prices():
    usage = UsageAssumptions(
        input_tokens_per_request=1000, output_tokens_per_request=500,
        requests_per_month=10000, retry_rate=0.1, infrastructure_cost_usd=25,
    )
    est = estimate_cost(_item(input_price_per_million=1.0, output_price_per_million=2.0), usage)
    assert est["effective_requests_per_month"] == pytest.approx(11000)
    expected = (11_000_000 / 1e6) * 1.0 + (5_500_000 / 1e6) * 2.0 + 25
    assert est["estimated_monthly_cost_usd"] == pytest.approx(expected)
    unknown = estimate_cost(_item(input_price_per_million=None, output_price_per_million=None), usage)
    assert unknown["estimated_monthly_cost_usd"] is None
    assert unknown["uncertainty"] == "unknown"


def test_catalog_items_from_db_do_not_fabricate_metrics(db_session):
    data = build_fixture_catalog(db_session)
    items = catalog_items_from_db(db_session)
    assert len(items) == 5
    by_id = {i.offering_id: i for i in items}
    assert by_id[data["offerings"]["cloud_alpha"].id].capabilities
    assert all(i.latency_ms is None and i.quality_index is None for i in items)
    assert by_id[data["offerings"]["cloud_beta"].id].output_price_per_million is None


# --- Private API integration ---
def _register(client, email: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "StrongPass123!"})
    assert r.status_code == 201, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def test_project_ownership_and_isolation(client, db_session):
    build_fixture_catalog(db_session)
    h1 = _register(client, "owner@example.com")
    h2 = _register(client, "other@example.com")
    created = client.post("/api/v1/projects", json={"name": "Private App"}, headers=h1)
    assert created.status_code == 201
    pid = created.json()["id"]
    assert client.get("/api/v1/projects", headers=h2).json() == []
    for method, path in [
        ("get", f"/api/v1/projects/{pid}"),
        ("patch", f"/api/v1/projects/{pid}"),
        ("post", f"/api/v1/projects/{pid}/archive"),
        ("post", f"/api/v1/projects/{pid}/recommendations"),
        ("delete", f"/api/v1/projects/{pid}"),
    ]:
        kwargs = {"json": {"description": "hijack"}} if method == "patch" else {"json": {}} if path.endswith("/recommendations") else {}
        resp = getattr(client, method)(path, headers=h2, **kwargs)
        assert resp.status_code == 404, (method, path, resp.text)
    assert client.get("/api/v1/projects", headers=h1).status_code == 200
    assert client.get("/api/v1/projects").status_code == 401


def test_project_lifecycle_import_clarification_recommendation_compare(client, db_session):
    data = build_fixture_catalog(db_session)
    h = _register(client, "builder@example.com")

    created = client.post("/api/v1/projects", json={"name": "Notes", "description": "Local notes"}, headers=h)
    pid = created.json()["id"]
    updated = client.patch(f"/api/v1/projects/{pid}", json={"description": "Offline notes"}, headers=h)
    assert updated.json()["description"] == "Offline notes"

    bad = client.post(f"/api/v1/projects/{pid}/import", files={"file": ("evil.exe", b"MZ", "application/octet-stream")}, headers=h)
    assert bad.status_code == 400

    imported = client.post(
        f"/api/v1/projects/{pid}/import",
        files={"file": ("README.md", SAMPLE_README.encode("utf-8"), "text/markdown")},
        headers=h,
    )
    assert imported.status_code == 200, imported.text
    body = imported.json()
    assert body["evidence"] and body["profile"]["confirmed"] is False
    profile_id = body["profile"]["id"]
    assert client.get(f"/api/v1/projects/{pid}/evidence", headers=h).json()[0]["filename"] == "README.md"

    blocked = client.post(f"/api/v1/projects/{pid}/recommendations", json={}, headers=h)
    assert blocked.status_code == 409

    confirmed = client.post(
        f"/api/v1/projects/{pid}/profiles/{profile_id}/confirm",
        json={"answers": {"required_tasks": ["large_language_models"], "deployment_type": "local"}, "confirm": True},
        headers=h,
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["confirmed"] is True
    assert confirmed.json()["requirements"]["required_tasks"] == ["large_language_models"]

    rec = client.post(
        f"/api/v1/projects/{pid}/recommendations",
        json={"mode": "local_only", "usage": {"requests_per_month": 5000}},
        headers=h,
    )
    assert rec.status_code == 201, rec.text
    result = rec.json()
    assert result["summary"]["evaluated"] == 5
    assert result["summary"]["included"] >= 1
    assert result["summary"]["excluded"] >= 1
    assert result["catalog_snapshot"]["content_sha256"]
    assert all("exclusion_reasons" for c in result["excluded"])
    assert result["summary"]["validation_plan"]
    included_ids = [c["offering_id"] for c in result["candidates"]]
    assert data["offerings"]["local_alpha"].id in included_ids
    assert data["offerings"]["cloud_alpha"].id not in included_ids

    compare = client.post(
        f"/api/v1/projects/{pid}/recommendations/{result['id']}/compare",
        json={"offering_ids": included_ids[:2]},
        headers=h,
    )
    assert compare.status_code == 200, compare.text
    assert len(compare.json()["comparison"]) == len(included_ids[:2])

    cost = client.post(
        "/api/v1/advisor/cost-estimate",
        json={"offering_id": data["offerings"]["cloud_alpha"].id, "usage": {"requests_per_month": 1000}},
        headers=h,
    )
    assert cost.status_code == 200
    assert cost.json()["estimate"]["estimated_monthly_cost_usd"] is not None

    assert client.post(f"/api/v1/projects/{pid}/archive", headers=h).json()["status"] == "archived"
    assert client.post(f"/api/v1/projects/{pid}/restore", headers=h).json()["status"] == "active"
    assert client.delete(f"/api/v1/projects/{pid}", headers=h).status_code == 204
    assert client.get(f"/api/v1/projects/{pid}", headers=h).status_code == 404
