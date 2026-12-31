"""Deterministic multi-criteria recommendation and cost estimation engine.

Hard constraints are applied before scoring; no score can override an exclusion.
Missing measurements are represented explicitly and reduce evidence coverage and
increase uncertainty rather than being silently treated as zero or free.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Optional

from app.core.enums import CATALOG_SNAPSHOT_VERSION, RecommendationMode, SCORING_VERSION, ScoringCriterion
from app.projects.schemas import Requirements, UsageAssumptions, Weights

CRITERIA = tuple(c.value for c in ScoringCriterion)
PRICE_PER_MILLION = "per_1M_tokens"

# Stable, nonnegative weights summing to 1 for every recommendation mode.
MODE_WEIGHTS: dict[RecommendationMode, dict[str, float]] = {
    RecommendationMode.ZERO_API_BUDGET: {
        "quality": 0.15, "cost": 0.55, "latency": 0.10, "reliability": 0.10, "integration_effort": 0.10
    },
    RecommendationMode.BALANCED: {
        "quality": 0.30, "cost": 0.20, "latency": 0.15, "reliability": 0.20, "integration_effort": 0.15
    },
    RecommendationMode.QUALITY_FIRST: {
        "quality": 0.55, "cost": 0.05, "latency": 0.10, "reliability": 0.20, "integration_effort": 0.10
    },
    RecommendationMode.SPEED_FIRST: {
        "quality": 0.15, "cost": 0.10, "latency": 0.50, "reliability": 0.15, "integration_effort": 0.10
    },
    RecommendationMode.PRIVACY_FIRST: {
        "quality": 0.20, "cost": 0.15, "latency": 0.10, "reliability": 0.35, "integration_effort": 0.20
    },
    RecommendationMode.LOCAL_ONLY: {
        "quality": 0.25, "cost": 0.25, "latency": 0.15, "reliability": 0.15, "integration_effort": 0.20
    },
    RecommendationMode.HYBRID: {
        "quality": 0.30, "cost": 0.20, "latency": 0.15, "reliability": 0.20, "integration_effort": 0.15
    },
    RecommendationMode.PRODUCTION_RELIABILITY: {
        "quality": 0.20, "cost": 0.10, "latency": 0.15, "reliability": 0.45, "integration_effort": 0.10
    },
}


@dataclass(frozen=True)
class CatalogItem:
    """Normalized view of a V1 Offering + Model + Provider + verified snapshots."""
    offering_id: int
    offering_slug: str
    provider_id: int
    provider_name: str
    model_id: int
    model_name: str
    model_version: Optional[str]
    deployment_type: Optional[str]
    availability_status: Optional[str]
    input_price_per_million: Optional[float]
    output_price_per_million: Optional[float]
    pricing_unit: Optional[str]
    currency: Optional[str]
    free_tier_available: Optional[bool]
    free_tier_type: Optional[str]
    context_window: Optional[int]
    hardware_requirements: Optional[str]
    license_name: Optional[str]
    capabilities: tuple[str, ...]
    input_modalities: tuple[str, ...]
    output_modalities: tuple[str, ...]
    documentation_url: Optional[str]
    pricing_url: Optional[str]
    latency_ms: Optional[float]
    uptime_percent: Optional[float]
    integration_effort: Optional[float]  # 0..1, lower is easier
    quality_index: Optional[float]       # 0..1, only when explicit verified evidence exists
    source_verified: bool
    source_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "offering_id": self.offering_id, "offering_slug": self.offering_slug,
            "provider_id": self.provider_id, "provider_name": self.provider_name,
            "model_id": self.model_id, "model_name": self.model_name,
            "model_version": self.model_version, "deployment_type": self.deployment_type,
            "availability_status": self.availability_status,
            "input_price_per_million": self.input_price_per_million,
            "output_price_per_million": self.output_price_per_million,
            "pricing_unit": self.pricing_unit, "currency": self.currency,
            "free_tier_available": self.free_tier_available, "free_tier_type": self.free_tier_type,
            "context_window": self.context_window, "hardware_requirements": self.hardware_requirements,
            "license_name": self.license_name, "capabilities": list(self.capabilities),
            "input_modalities": list(self.input_modalities), "output_modalities": list(self.output_modalities),
            "documentation_url": self.documentation_url, "pricing_url": self.pricing_url,
            "source_verified": self.source_verified, "source_count": self.source_count,
        }


def _str_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(v) for v in value]
    return []


def catalog_items_from_db(session: Any) -> list[CatalogItem]:
    """Build neutral catalog items from V1 ORM rows without altering V1 data."""
    from app.core.enums import SnapshotEntityType, VerificationStatus
    from app.db.models import Model, Offering, Provider, Snapshot

    rows = (
        session.query(Offering, Model, Provider)
        .join(Model, Offering.model_id == Model.id)
        .join(Provider, Offering.provider_id == Provider.id)
        .order_by(Offering.id)
        .all()
    )
    snapshots = session.query(Snapshot).all()
    offering_snaps: dict[int, list[Snapshot]] = {}
    for snap in snapshots:
        if snap.entity_type == SnapshotEntityType.OFFERING:
            offering_snaps.setdefault(snap.entity_id, []).append(snap)

    items: list[CatalogItem] = []
    for off, model, provider in rows:
        snaps = offering_snaps.get(off.id, [])
        metrics = _verified_metrics(snaps)
        caps = _str_list(model.capabilities)
        if off.tool_calling is True and "tool_calling" not in caps:
            caps.append("tool_calling")
        if off.structured_output is True and "structured_output" not in caps:
            caps.append("structured_output")
        modalities = _str_list(model.supported_modalities)
        in_mods = [m for m in modalities if m in {"text", "image", "audio", "video", "document"}]
        out_mods: list[str] = []
        if "large_language_models" in caps or "coding" in caps or "reasoning" in caps:
            out_mods.append("text")
        if "image_generation" in caps:
            out_mods.append("image")
        if "text_to_speech" in caps or "speech_recognition" in caps:
            out_mods.append("audio")
        items.append(CatalogItem(
            offering_id=off.id,
            offering_slug=off.slug,
            provider_id=provider.id,
            provider_name=provider.name,
            model_id=model.id,
            model_name=model.name,
            model_version=off.model_version or model.model_family,
            deployment_type=off.deployment_type.value if off.deployment_type else None,
            availability_status=off.availability_status.value if off.availability_status else None,
            input_price_per_million=float(off.input_price) if off.input_price is not None else None,
            output_price_per_million=float(off.output_price) if off.output_price is not None else None,
            pricing_unit=off.pricing_unit,
            currency=off.currency,
            free_tier_available=off.free_tier_available,
            free_tier_type=off.free_tier_type.value if off.free_tier_type else None,
            context_window=off.context_window,
            hardware_requirements=off.hardware_requirements,
            license_name=model.license,
            capabilities=tuple(dict.fromkeys(caps)),
            input_modalities=tuple(dict.fromkeys(in_mods)),
            output_modalities=tuple(dict.fromkeys(out_mods)),
            documentation_url=off.documentation_url or provider.documentation_url,
            pricing_url=provider.website_url,
            latency_ms=metrics.get("latency_ms"),
            uptime_percent=metrics.get("uptime_percent"),
            integration_effort=metrics.get("integration_effort"),
            quality_index=metrics.get("quality_index"),
            source_verified=any(s.verification_status == VerificationStatus.VERIFIED for s in snaps),
            source_count=len(snaps),
        ))
    return items


def _verified_metrics(snapshots: list[Any]) -> dict[str, float]:
    """Read only explicitly recorded numeric metadata from verified snapshots.

    V1 seed snapshots do not contain latency/uptime/quality measurements, so those
    criteria remain unknown until a verified source supplies them.
    """
    from app.core.enums import VerificationStatus

    result: dict[str, float] = {}
    for snap in snapshots:
        if snap.verification_status != VerificationStatus.VERIFIED:
            continue
        payload = snap.payload or {}
        if not isinstance(payload, dict):
            continue
        for key in ("latency_ms", "uptime_percent", "integration_effort", "quality_index"):
            if key not in result:
                val = payload.get(key)
                if isinstance(val, (int, float)) and not isinstance(val, bool) and 0 <= val <= 100000:
                    result[key] = float(val)
    return result


def catalog_snapshot(items: list[CatalogItem]) -> dict[str, Any]:
    """Deterministic content hash of the catalog used for a recommendation."""
    canonical = json.dumps(
        sorted((i.to_dict() for i in items), key=lambda d: d["offering_id"]),
        sort_keys=True, default=str,
    )
    return {
        "version": CATALOG_SNAPSHOT_VERSION,
        "offering_count": len(items),
        "content_sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
    }


def estimate_cost(item: CatalogItem, usage: UsageAssumptions) -> dict[str, Any]:
    """Estimate monthly cost from available pricing; unknown prices are never free."""
    effective_requests = usage.requests_per_month * (1 + usage.retry_rate)
    total_input = effective_requests * usage.input_tokens_per_request
    total_output = effective_requests * usage.output_tokens_per_request
    supports_unit = (item.pricing_unit or "").lower() == PRICE_PER_MILLION.lower() or item.pricing_unit is None
    price_known = (
        item.input_price_per_million is not None
        and item.output_price_per_million is not None
        and item.currency == "USD"
        and supports_unit
    )
    if price_known:
        input_cost = (total_input / 1_000_000) * item.input_price_per_million
        output_cost = (total_output / 1_000_000) * item.output_price_per_million
        api_cost = input_cost + output_cost
    else:
        input_cost = output_cost = api_cost = None
    if api_cost is None:
        total = None
        uncertainty = "unknown"
        note = "Pricing is unknown or uses an unsupported unit; cost is not assumed to be free."
    else:
        total = api_cost + usage.infrastructure_cost_usd
        uncertainty = "known" if item.deployment_type == "cloud" else "partial"
        note = "Based on declared USD per 1M token pricing and user-provided usage assumptions."
    return {
        "currency": "USD",
        "effective_requests_per_month": round(effective_requests, 2),
        "total_input_tokens": round(total_input, 2),
        "total_output_tokens": round(total_output, 2),
        "input_cost_usd": round(input_cost, 4) if input_cost is not None else None,
        "output_cost_usd": round(output_cost, 4) if output_cost is not None else None,
        "api_cost_usd": round(api_cost, 4) if api_cost is not None else None,
        "infrastructure_cost_usd": round(usage.infrastructure_cost_usd, 4),
        "estimated_monthly_cost_usd": round(total, 4) if total is not None else None,
        "uncertainty": uncertainty,
        "note": note,
        "price_known": price_known,
    }


TASK_CAPABILITIES: dict[str, set[str]] = {
    "large_language_models": {"large_language_models", "text_generation", "chat", "tool_calling", "structured_output"},
    "embeddings": {"embeddings"},
    "reranking": {"reranking"},
    "coding": {"coding"},
    "reasoning": {"reasoning"},
    "computer_vision": {"computer_vision", "vision"},
    "ocr": {"ocr", "vision"},
    "image_generation": {"image_generation"},
    "speech_recognition": {"speech_recognition", "audio_transcription"},
    "text_to_speech": {"text_to_speech", "audio_generation"},
    "translation": {"translation"},
    "local_inference": {"local_inference"},
}


def hard_constraints(req: Requirements, item: CatalogItem, mode: RecommendationMode) -> list[str]:
    """Return exclusion reasons. Hard constraints are never overridden by scores."""
    reasons: list[str] = []
    if item.availability_status == "deprecated":
        reasons.append("Offering is deprecated.")
    elif item.availability_status == "unavailable":
        reasons.append("Offering is unavailable.")

    dep = item.deployment_type
    if mode == RecommendationMode.LOCAL_ONLY or req.deployment_type == "offline":
        if dep != "local":
            reasons.append("Required offline/local-only deployment excludes cloud and hybrid offerings.")
    elif mode == RecommendationMode.HYBRID:
        if dep not in ("hybrid", "cloud"):
            reasons.append("Hybrid mode requires a hybrid or cloud-capable offering.")
    elif req.deployment_type == "local" and dep != "local":
        reasons.append("Local deployment requirement excludes non-local offerings.")
    elif req.deployment_type == "cloud" and dep == "local":
        reasons.append("Cloud deployment requirement excludes local-only offerings.")
    elif req.deployment_type == "hybrid" and dep != "hybrid":
        reasons.append("Hybrid deployment requirement excludes non-hybrid offerings.")

    if req.data_may_leave_local is False and dep in ("cloud", "hybrid"):
        reasons.append("Privacy requirement forbids user data leaving the local environment.")

    zero_budget = mode == RecommendationMode.ZERO_API_BUDGET or req.zero_api_budget is True or req.monthly_budget_usd == 0
    if zero_budget and dep == "cloud" and not item.free_tier_available:
        reasons.append("Zero API budget excludes paid cloud offerings without a declared free tier.")

    caps = set(item.capabilities)
    for task in req.required_tasks:
        needed = TASK_CAPABILITIES.get(task)
        if needed and not (caps & needed):
            reasons.append(f"Missing declared capability for required task '{task}'.")
    missing_caps = sorted(set(req.required_capabilities) - caps)
    if missing_caps:
        reasons.append(f"Missing required capabilities: {', '.join(missing_caps)}.")
    missing_in = sorted(set(req.input_modalities) - set(item.input_modalities))
    if missing_in:
        reasons.append(f"Does not declare input modalities: {', '.join(missing_in)}.")
    missing_out = sorted(set(req.output_modalities) - set(item.output_modalities))
    if missing_out:
        reasons.append(f"Does not declare output modalities: {', '.join(missing_out)}.")

    if req.monthly_budget_usd is not None and dep == "cloud" and not zero_budget:
        est = estimate_cost(item, UsageAssumptions())
        if est["estimated_monthly_cost_usd"] is not None and est["estimated_monthly_cost_usd"] > req.monthly_budget_usd:
            reasons.append("Estimated baseline monthly cost exceeds the stated budget.")
        elif est["estimated_monthly_cost_usd"] is None:
            reasons.append("Pricing is unknown and cannot be confirmed within the stated budget.")

    if req.hardware_limitations and dep == "local" and item.hardware_requirements:
        m = re.search(r"(\d+)\s*gb\s*(vram|ram|memory)", req.hardware_limitations, re.I)
        req_m = re.search(r"(\d+)\s*gb", item.hardware_requirements, re.I)
        if m and req_m and "no gpu" not in req.hardware_limitations.lower() and "cpu-only" not in req.hardware_limitations.lower():
            if int(req_m.group(1)) > int(m.group(1)):
                reasons.append("Declared hardware requirement exceeds user-provided memory limit.")

    if req.license_requirements:
        allowed = {s.lower() for s in req.license_requirements}
        lic = (item.license_name or "").lower()
        if not lic or not any(a in lic for a in allowed):
            reasons.append("License does not satisfy stated licensing requirements.")

    return reasons


def _minmax(value: float, low: float, high: float) -> float:
    if high <= low:
        return 0.5
    return max(0.0, min(1.0, (value - low) / (high - low)))


def normalize_metrics(items: list[CatalogItem]) -> dict[int, dict[str, Optional[float]]]:
    """Normalize comparable metrics to 0..1 across the candidate catalog."""
    prices_in = [i.input_price_per_million for i in items if i.input_price_per_million is not None]
    prices_out = [i.output_price_per_million for i in items if i.output_price_per_million is not None]
    latencies = [i.latency_ms for i in items if i.latency_ms is not None]
    efforts = [i.integration_effort for i in items if i.integration_effort is not None]
    qualities = [i.quality_index for i in items if i.quality_index is not None]
    uptimes = [i.uptime_percent for i in items if i.uptime_percent is not None]

    p_in = (min(prices_in), max(prices_in)) if prices_in else None
    p_out = (min(prices_out), max(prices_out)) if prices_out else None
    l_range = (min(latencies), max(latencies)) if latencies else None
    e_range = (min(efforts), max(efforts)) if efforts else None
    q_range = (min(qualities), max(qualities)) if qualities else None
    u_range = (min(uptimes), max(uptimes)) if uptimes else None

    result: dict[int, dict[str, Optional[float]]] = {}
    for item in items:
        cost = None
        if item.input_price_per_million is not None and item.output_price_per_million is not None and p_in and p_out:
            blended = 0.6 * item.input_price_per_million + 0.4 * item.output_price_per_million
            lo = 0.6 * p_in[0] + 0.4 * p_out[0]
            hi = 0.6 * p_in[1] + 0.4 * p_out[1]
            cost = 1.0 - _minmax(blended, lo, hi)
        elif item.deployment_type == "local" and item.free_tier_available is True:
            cost = 1.0
        norm: dict[str, Optional[float]] = {
            "cost": cost,
            "latency": 1.0 - _minmax(item.latency_ms, *l_range) if item.latency_ms is not None and l_range else None,
            "integration_effort": 1.0 - _minmax(item.integration_effort, *e_range) if item.integration_effort is not None and e_range else None,
            "quality": _minmax(item.quality_index, *q_range) if item.quality_index is not None and q_range else None,
            "reliability": _minmax(item.uptime_percent, *u_range) if item.uptime_percent is not None and u_range else None,
        }
        result[item.offering_id] = norm
    return result


def resolve_weights(mode: RecommendationMode, custom: Optional[Weights] = None) -> Weights:
    if custom is not None:
        return custom
    return Weights.model_validate(MODE_WEIGHTS[mode])


def score_candidate(
    item: CatalogItem,
    normalized: dict[str, Optional[float]],
    weights: Weights,
) -> dict[str, Any]:
    """Score = sum(weight × normalized metric) over declared criteria.

    Missing measurements contribute 0 to the weighted sum and are reported
    explicitly in evidence_coverage and limitations; no values are fabricated.
    """
    breakdown: dict[str, Optional[float]] = {}
    weighted_sum = 0.0
    used_weight = 0.0
    for criterion in CRITERIA:
        metric = normalized.get(criterion)
        w = getattr(weights, criterion)
        breakdown[criterion] = None if metric is None else round(metric, 4)
        if metric is not None:
            weighted_sum += w * metric
            used_weight += w
    covered = [c for c in CRITERIA if breakdown[c] is not None]
    coverage = round(len(covered) / len(CRITERIA), 4)
    uncertainty = "low" if coverage >= 0.8 else ("medium" if coverage >= 0.5 else "high")
    advantages: list[str] = []
    limitations: list[str] = []
    if item.free_tier_available:
        advantages.append("Declared free tier or local execution available.")
    if item.source_verified:
        advantages.append("Catalog provenance includes a verified source.")
    else:
        limitations.append("No verified source snapshot available in the catalog.")
    if item.context_window:
        advantages.append(f"Declared context window: {item.context_window:,} tokens.")
    if item.hardware_requirements and item.deployment_type == "local":
        limitations.append(f"Hardware requirement: {item.hardware_requirements}")
    if item.input_price_per_million is None or item.output_price_per_million is None:
        limitations.append("Pricing measurement is unknown in the catalog.")
    for criterion in CRITERIA:
        if breakdown[criterion] is None and getattr(weights, criterion) > 0:
            limitations.append(f"No normalized measurement for '{criterion}' (contributes 0 to score).")
    return {
        "score": round(weighted_sum, 6),
        "conditional_score": round(weighted_sum / used_weight, 6) if used_weight > 0 else None,
        "criteria_scores": breakdown,
        "evidence_coverage": {
            "ratio": coverage,
            "covered_criteria": covered,
            "missing_criteria": [c for c in CRITERIA if breakdown[c] is None],
            "uncertainty": uncertainty,
            "verified_sources": item.source_count,
            "source_verified": item.source_verified,
        },
        "advantages": advantages,
        "limitations": limitations,
        "used_weight": round(used_weight, 6),
    }


def _stable_sort_key(candidate: dict[str, Any], item: CatalogItem) -> tuple[Any, ...]:
    # Descending score, then deterministic tie-breakers: coverage, verified sources, offering id.
    return (-candidate["score"], -candidate["evidence_coverage"]["ratio"], -item.source_count, item.offering_id)


def recommend(
    items: list[CatalogItem],
    req: Requirements,
    mode: RecommendationMode,
    usage: UsageAssumptions,
    weights: Optional[Weights] = None,
    benchmark_evidence: Optional[dict[int, dict[str, Any]]] = None,
) -> dict[str, Any]:
    """Produce ranked included candidates and explicit exclusion reasons."""
    resolved = resolve_weights(mode, weights)
    normalized = normalize_metrics(items)
    benchmark_evidence = benchmark_evidence or {}
    if benchmark_evidence:
        # Do not mix generic catalog measurements with task-specific benchmark evidence;
        # untested offerings stay unknown for these two benchmark-derived criteria.
        for metrics in normalized.values():
            metrics["quality"] = None
            metrics["latency"] = None
    benchmark_latencies = [
        float(value["mean_latency_ms"])
        for value in benchmark_evidence.values()
        if value.get("mean_latency_ms") is not None
    ]
    latency_min = min(benchmark_latencies) if benchmark_latencies else None
    latency_max = max(benchmark_latencies) if benchmark_latencies else None
    for offering_id, evidence in benchmark_evidence.items():
        metrics = normalized.get(offering_id)
        if metrics is None:
            continue
        primary = next((
            evidence.get(key) for key in (
                "f1", "accuracy", "exact_match", "schema_compliance", "safe_checks_passed"
            ) if evidence.get(key) is not None
        ), None)
        if primary is not None:
            metrics["quality"] = max(0.0, min(1.0, float(primary)))
        latency = evidence.get("mean_latency_ms")
        if latency is not None and latency_min is not None:
            metrics["latency"] = (
                1.0 if latency_max == latency_min
                else 1.0 - ((float(latency) - latency_min) / (latency_max - latency_min))
            )
    included: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []

    for item in items:
        reasons = hard_constraints(req, item, mode)
        cost = estimate_cost(item, usage)
        base = {
            "offering_id": item.offering_id,
            "provider": item.provider_name,
            "model": f"{item.model_name}" + (f" {item.model_version}" if item.model_version else ""),
            "model_version": item.model_version,
            "deployment_type": item.deployment_type or "unknown",
            "compatibility": "compatible" if not reasons else "excluded",
            "availability_status": item.availability_status or "unknown",
            "pricing": {
                "input_price_per_million": item.input_price_per_million,
                "output_price_per_million": item.output_price_per_million,
                "unit": item.pricing_unit or ("USD per 1M tokens" if item.input_price_per_million is not None else "unknown"),
                "currency": item.currency or "unknown",
                "free_tier_available": item.free_tier_available,
                "free_tier_type": item.free_tier_type,
            },
            "documentation_url": item.documentation_url,
            "pricing_url": item.pricing_url,
            "cost_estimate": cost,
        }
        if reasons:
            excluded.append({**base, "exclusion_reasons": reasons})
            continue
        scored = score_candidate(item, normalized[item.offering_id], resolved)
        candidate_benchmark = benchmark_evidence.get(item.offering_id)
        if candidate_benchmark:
            scored["advantages"].append(
                f"Comparable benchmark evidence supplied by run #{candidate_benchmark['run_id']} "
                f"({candidate_benchmark['task_category']}, dataset {candidate_benchmark['dataset_hash'][:12]})."
            )
        included.append({
            "item": item,
            "candidate": {
                **base,
                "score": scored["score"],
                "conditional_score": scored["conditional_score"],
                "criteria_scores": scored["criteria_scores"],
                "evidence_coverage": scored["evidence_coverage"],
                "explanation": _build_explanation(item, scored, resolved),
                "advantages": scored["advantages"],
                "limitations": scored["limitations"],
                "exclusion_reasons": [],
                "benchmark_evidence": candidate_benchmark,
            },
        })

    included.sort(key=lambda pair: _stable_sort_key(pair["candidate"], pair["item"]))
    ranked = []
    for idx, pair in enumerate(included, start=1):
        cand = pair["candidate"]
        cand["rank"] = idx
        cand["alternatives"] = _alternatives(pair["item"], [p["item"] for p in included])
        ranked.append(cand)

    unknown_critical: list[str] = []
    if req.zero_api_budget is None and req.monthly_budget_usd is None:
        unknown_critical.append("monthly_budget_usd")
    if req.data_may_leave_local is None:
        unknown_critical.append("data_may_leave_local")
    if req.deployment_type is None:
        unknown_critical.append("deployment_type")
    if req.hardware_limitations is None and (mode == RecommendationMode.LOCAL_ONLY or req.deployment_type in ("local", "offline")):
        unknown_critical.append("hardware_limitations")
    if not req.required_tasks:
        unknown_critical.append("required_tasks")

    return {
        "mode": mode.value,
        "scoring_version": SCORING_VERSION,
        "catalog_snapshot": catalog_snapshot(items),
        "weights": resolved.model_dump(),
        "summary": {
            "evaluated": len(items),
            "included": len(ranked),
            "excluded": len(excluded),
            "unknown_critical_constraints": unknown_critical,
            "uncertainty_note": (
                "Missing metrics are not fabricated; they contribute 0 to the weighted sum and "
                "are reported per candidate as evidence coverage and uncertainty."
            ),
            "validation_plan": _validation_plan(req, mode, ranked),
            "benchmark_evidence": {
                "run_ids": sorted({v["run_id"] for v in benchmark_evidence.values()}),
                "provenance_note": "Only completed runs with matching task, dataset hash and evaluation method are used; untested offerings retain unknown measurements.",
            } if benchmark_evidence else None,
        },
        "candidates": ranked,
        "excluded": excluded,
    }


def _build_explanation(item: CatalogItem, scored: dict[str, Any], weights: Weights) -> str:
    parts = [f"{item.provider_name} / {item.model_name} ({item.deployment_type or 'unknown deployment'})."]
    parts.append(f"Weighted score {scored['score']:.3f} with {int(scored['evidence_coverage']['ratio'] * 100)}% criteria coverage.")
    top = sorted(
        [(getattr(weights, c), c, scored["criteria_scores"].get(c)) for c in CRITERIA],
        key=lambda x: -x[0],
    )
    for w, c, val in top[:2]:
        if w > 0 and val is not None:
            parts.append(f"Normalized {c} metric: {val:.2f}.")
        elif w > 0:
            parts.append(f"{c} measurement is unknown.")
    return " ".join(parts)


def _alternatives(item: CatalogItem, candidates: list[CatalogItem]) -> dict[str, list[int]]:
    """Cheaper and local alternatives where catalog evidence permits."""
    cheaper: list[int] = []
    local: list[int] = []
    my_cost = (item.input_price_per_million or 0) + (item.output_price_per_million or 0)
    for other in candidates:
        if other.offering_id == item.offering_id or other.model_id == item.model_id:
            continue
        if other.input_price_per_million is not None and other.output_price_per_million is not None:
            other_cost = other.input_price_per_million + other.output_price_per_million
            if (item.input_price_per_million is None or item.output_price_per_million is None) or other_cost < my_cost:
                cheaper.append(other.offering_id)
        if other.deployment_type == "local" and item.deployment_type != "local":
            local.append(other.offering_id)
    return {"cheaper_replacements": cheaper[:3], "local_alternatives": local[:3]}


def _validation_plan(req: Requirements, mode: RecommendationMode, ranked: list[dict[str, Any]]) -> list[str]:
    plan = [
        "Run a small representative prompt set against the top 1-2 candidates and record latency and output quality.",
        "Verify pricing, rate limits and free-tier conditions against the official documentation before committing.",
    ]
    if req.required_tasks:
        plan.append(f"Create task-specific acceptance tests for: {', '.join(req.required_tasks)}.")
    if mode in (RecommendationMode.LOCAL_ONLY, RecommendationMode.ZERO_API_BUDGET) or req.deployment_type in ("local", "offline"):
        plan.append("Benchmark local inference on the target hardware with realistic context lengths and concurrency.")
    if req.data_may_leave_local is False:
        plan.append("Audit network egress and provider data-handling terms to confirm no user data leaves the environment.")
    if req.supported_human_languages:
        plan.append(f"Evaluate output quality for required human languages: {', '.join(req.supported_human_languages)}.")
    return plan
