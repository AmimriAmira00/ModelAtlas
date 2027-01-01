"""Hard eligibility first; retrieve evidence, then render a constrained answer."""
import re
from dataclasses import replace
from datetime import datetime, timezone

import httpx
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.core.config import get_settings
from app.core.enums import DeploymentType, RecommendationMode
from app.core.errors import APIError
from app.db.models import Offering, Project, ProjectProfile
from app.discovery.index import Offline, clean, documents, encoder, similarities, terms
from app.projects.engine import catalog_items_from_db, estimate_cost, hard_constraints
from app.projects.schemas import Requirements, UsageAssumptions


class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)
    query: str = Field(min_length=1, max_length=600)
    previous: list[str] = Field(default_factory=list, max_length=4)
    profile_id: int | None = None
    deployment: DeploymentType | None = None
    license: str | None = Field(None, max_length=160)
    capabilities: list[str] = Field(default_factory=list, max_length=32)
    budget: float | None = Field(None, ge=0)
    free: bool = False
    usage: UsageAssumptions = Field(default_factory=UsageAssumptions)
    rerank: bool = True
    alternative_to: int | None = None


def freshness(date):
    if not date:
        return "unknown"
    age = datetime.now(timezone.utc) - date.replace(tzinfo=date.tzinfo or timezone.utc)
    return "outdated" if age.days >= get_settings().discovery_stale_days else "recent"


def constraints(db, q, owner):
    if q.profile_id is None:
        return Requirements()
    profile = db.scalar(select(ProjectProfile).join(Project).where(
        ProjectProfile.id == q.profile_id, Project.user_id == owner, ProjectProfile.confirmed.is_(True)))
    if not profile:
        raise APIError(404, "not_found", "Confirmed profile not found.")
    return Requirements.model_validate(profile.requirements_json)


def monthly(item, usage):
    if item.deployment_type == "local" and item.free_tier_type == "local_execution":
        return usage.infrastructure_cost_usd
    if not item.pricing_unit:
        return None
    cost = estimate_cost(item, usage)["estimated_monthly_cost_usd"]
    if cost is None:
        return None
    # V3 rounds for display. Preserve tiny positive amounts for hard budget comparisons.
    return usage.infrastructure_cost_usd + usage.requests_per_month * (1 + usage.retry_rate) * (
        usage.input_tokens_per_request * item.input_price_per_million
        + usage.output_tokens_per_request * item.output_price_per_million) / 1_000_000


def profile_fit(req, item, offering):
    if hard_constraints(req.model_copy(update={"monthly_budget_usd": None}), item, RecommendationMode.BALANCED):
        return False
    if not {s.casefold() for s in req.supported_human_languages} <= {s.casefold() for s in offering.supported_languages or []}:
        return False
    if req.hardware_limitations and item.deployment_type == "local":
        hardware = (item.hardware_requirements or "").lower()
        if not hardware:
            return False
        if re.search("cpu.only|no gpu", req.hardware_limitations, re.I) and "cpu" not in hardware:
            return False
        for amount, unit in re.findall(r"(\d+)\s*gb\s*(vram|ram|memory)", req.hardware_limitations.lower()):
            needed = re.search(r"(\d+)\s*gb\s*" + unit, hardware)
            if not needed or int(needed[1]) > int(amount):
                return False
    latency = re.search(r"(\d+(?:\.\d+)?)\s*(ms|seconds?|s)\b", req.latency_requirement or "", re.I)
    if latency and (item.latency_ms is None or item.latency_ms > float(latency[1]) * (1 if latency[2].lower()=="ms" else 1000)):
        return False
    return True


def citation(d):
    url = f"/api/v1/community/contributions/{d.ref}" if d.kind == "community" else d.url
    return dict(key=d.key, kind=d.kind, text=d.body[:380], url=url, date=d.date,
                freshness=freshness(d.date), verification=d.verification)


def search(db, q: Query, owner=None, assistant=False):
    req = constraints(db, q, owner)
    parts = [*q.previous, q.query]
    if any(len(v) > 600 or not clean(v) or "[REDACTED]" in clean(v) for v in parts):
        raise APIError(422, "invalid_query", "Remove credentials or unsafe instructions.")
    text = " ".join(clean(v) for v in parts).casefold()
    words = set(terms(text))
    caps = {v.casefold().strip().replace(" ", "_") for v in q.capabilities}
    if re.search(r"\b(json|structured output)\b", text):
        caps.add("structured_output")
    if words & {"embedding", "embeddings"}:
        caps.add("embeddings")
    if "tool calling" in text:
        caps.add("tool_calling")
    free = q.free or bool(re.search(r"\bfree\b", text))
    deployments = {x for x in ("local", "cloud", "hybrid") if x in words}
    if "offline" in words or "no cloud" in text:
        deployments.add("local")
        if "no cloud" in text:
            deployments.discard("cloud")
    if q.deployment:
        deployments.add(q.deployment.value)
    if re.search(r"\bapis?\b", text) and not deployments:
        deployments.add("cloud")
    limits = [v for v in [q.budget, req.monthly_budget_usd] if v is not None]
    limits.extend(float(v) for v in re.findall(r"\$\s*(\d{1,12}(?:\.\d+)?)\s*(?:/|per |a )?month", text))
    if req.zero_api_budget:
        limits.append(0)
    usage = q.usage
    if req.expected_request_volume and "requests_per_month" not in usage.model_fields_set:
        usage = usage.model_copy(update={"requests_per_month": req.expected_request_volume})
    items = catalog_items_from_db(db)
    offerings = {o.id: o for o in db.scalars(select(Offering))}
    anchor = next((i for i in items if i.offering_id == q.alternative_to), None)
    if q.alternative_to is not None and not anchor:
        raise APIError(404, "not_found", "Reference offering not found.")
    cheaper = bool(words & {"cheaper", "expensive", "affordable", "inexpensive", "cheap"})
    if not anchor and (cheaper or words & {"alternative", "alternatives"}):
        anchor = next((i for i in items if i.model_name.casefold() in text), None)
    if anchor and cheaper:
        reference = monthly(anchor, usage)
    docs = {d.key: d for d in documents(db)}
    try:
        provider = encoder()
        scores = similarities(db, docs, text, provider)
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        provider = Offline()
        scores = similarities(db, docs, text, provider)
    ranked = {}
    for doc in docs.values():
        hits = words.intersection(terms(doc.body))
        score = .55 * len(hits) / max(len(words), 1) + .45 * max(0, scores.get(doc.key, 0))
        if q.rerank:
            score += .2 * (q.query.casefold() in doc.body.casefold())
            score *= .85 if freshness(doc.date) == "outdated" else 1
        ranked.setdefault((doc.entity, doc.entity_id), []).append((score, doc))
    results = []
    for i in items:
        o = offerings.get(i.offering_id)
        if o is None:
            continue
        disabled = {k for k in ("tool_calling", "structured_output") if getattr(o, k) is False}
        if disabled:
            i = replace(i, capabilities=tuple(c for c in i.capabilities if c not in disabled))
        if not profile_fit(req, i, o):
            continue
        if deployments and deployments != {i.deployment_type}:
            continue
        if req.deployment_type == "cloud" and i.deployment_type != "cloud":
            continue
        if req.data_may_leave_local is False and i.deployment_type != "local":
            continue
        if free and i.free_tier_available is not True:
            continue
        if not caps <= set(i.capabilities):
            continue
        if q.license and q.license.casefold() != (i.license_name or "").casefold():
            continue
        if req.license_requirements and (i.license_name or "").casefold() not in {s.casefold() for s in req.license_requirements}:
            continue
        if anchor and (anchor.model_id == i.model_id or not set(anchor.capabilities).intersection(i.capabilities)):
            continue
        cost = monthly(i, usage)
        if limits and (cost is None or cost > min(limits)):
            continue
        if cheaper and (cost is None or (anchor and (reference is None or cost >= reference))):
            continue
        if "multilingual" in words and len(o.supported_languages or []) < 2 and "multilingual" not in (o.supported_languages or []):
            continue
        if words & {"classification", "classify", "categorize"} and not set(i.capabilities) & {"classification", "text_classification", "document_classification"}:
            continue
        related = [pair for k in [("offering", o.id), ("model", o.model_id), ("provider", o.provider_id)]
                   for pair in ranked.get(k, [])]
        related.sort(key=lambda p: (-p[0], -p[1].ref))
        score = related[0][0]
        if score < .08 and words and not (anchor or caps or deployments or free or cheaper or limits):
            continue
        primary = docs[f"offering:{o.id}"]
        evidence = [primary]
        for kind in ("model", "documentation", "community", "provider"):
            doc = next((d for s, d in related if d.kind == kind and (s > .05 or kind in ("model", "documentation"))), None)
            if doc:
                evidence.append(doc)
        results.append(dict(id=o.id, name=clean(i.model_name), provider=clean(i.provider_name),
                            deployment=i.deployment_type, capabilities=[clean(c) for c in i.capabilities],
                            license=clean(i.license_name), free=i.free_tier_available, monthly_usd=float(f"{cost:.9g}") if cost is not None else None,
                            hardware=clean(i.hardware_requirements), availability=i.availability_status,
                            freshness=freshness(primary.date), score=round(score, 5),
                            evidence=[citation(d) for d in evidence]))
    results.sort(key=lambda r: (r["monthly_usd"] if cheaper and r["monthly_usd"] is not None else
                                float("inf") if cheaper else 0, -r["score"], r["id"]))
    # Standalone observations have no offering whose constraints could be checked.
    observations = []
    if not (q.profile_id or q.license or caps or deployments or free or cheaper or limits or anchor):
        observations = [citation(d) for pairs in ranked.values() for score,d in pairs
                        if d.entity == "community" and score >= .15][:5]
    answer = []
    if assistant:
        for r in results[:3]:
            price = "unknown" if r["monthly_usd"] is None else f"${r['monthly_usd']} estimated"
            tier = {True: "listed", False: "none", None: "unknown"}[r["free"]]
            refs = " ".join(f"[{d['key']}]" for d in r["evidence"] if d["kind"] in ("offering","model"))
            detail = f" · hardware: {r['hardware'] or 'unknown'}" if r["deployment"] == "local" else ""
            answer.append(f"{r['name']} via {r['provider']} · {r['deployment'] or 'deployment unknown'} · "
                          f"{', '.join(r['capabilities']) or 'capabilities unknown'} · free tier: {tier} · "
                          f"monthly cost: {price}{detail} · availability: {r['availability'] or 'unknown'} · "
                          f"freshness: {r['freshness']} {refs}")
        if results:
            for source in results[0]["evidence"]:
                if source["kind"] in ("documentation","community"):
                    label = "Verified source excerpt" if source["kind"] == "documentation" else "Community observation"
                    answer.append(f"{label} ({source['freshness']}) [{source['key']}]: “{source['text']}”")
        if not answer:
            answer.append("Insufficient evidence for a match under these constraints.")
        answer.append("Check official documentation for current availability, prices, quotas and hardware. "
                      "Community observations are separate from catalog facts. Relevance alone cannot confirm suitability.")
    return dict(results=results[:30], observations=observations, answer=answer, version=provider.version, usage=usage.model_dump(),
                filters=dict(deployment=sorted(deployments), capabilities=sorted(caps), free=free,
                             budget=min(limits) if limits else None, license=q.license))
