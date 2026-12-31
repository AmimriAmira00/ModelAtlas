"""Rank compatible components with V3, then compare bounded assignment alternatives."""
import re

from app.core.enums import RecommendationMode as Mode
from app.projects.engine import CatalogItem, TASK_CAPABILITIES, catalog_snapshot, recommend
from app.projects.schemas import Requirements, UsageAssumptions
from app.workflows.graph import Draft, Graph, Node, invalid
from app.workflows.templates import ALIASES, INPUTS, OUTPUTS, decompose

TEXT_TASKS = {"summary", "text_classification", "information_extraction", "dispatch", "synthesis",
              "evaluation", "revision", "large_language_models"}
MODES = {"speed": Mode.SPEED_FIRST, "quality": Mode.QUALITY_FIRST, "privacy": Mode.PRIVACY_FIRST,
         "reliability": Mode.PRODUCTION_RELIABILITY}


def compatible(node: Node, item: CatalogItem, req: Requirements, usage: UsageAssumptions) -> bool:
    cap = ALIASES.get(node.capability, node.capability)
    caps = set(item.capabilities)
    if item.deployment_type not in ("local", "cloud", "hybrid") or item.availability_status not in ("available", "beta"):
        return False
    if cap in TEXT_TASKS:
        if not caps.intersection({cap, "large_language_models", "chat", "text_generation"}):
            return False
    elif cap == "structured_json_extraction":
        if not caps.intersection({cap, "structured_output"}):
            return False
    elif not caps.intersection(TASK_CAPABILITIES.get(cap, {cap})):
        return False
    if node.input_schema != INPUTS.get(cap, node.input_schema):
        return False
    modality = "text" if node.input_schema == "json" else node.input_schema
    if item.input_modalities and modality not in item.input_modalities:
        return False
    if not item.input_modalities and modality != INPUTS.get(cap, "text"):
        return False
    if node.output_schema != OUTPUTS.get(cap, "text") and not (
        node.output_schema == "json" and "structured_output" in caps and cap not in OUTPUTS
    ):
        return False
    if item.context_window and usage.input_tokens_per_request + usage.output_tokens_per_request > item.context_window:
        return False
    if item.deployment_type == "local" and req.hardware_limitations:
        hardware = (item.hardware_requirements or "").lower()
        limit = req.hardware_limitations.lower()
        ram = re.search(r"(\d+)\s*gb", limit)
        needed = re.search(r"(\d+)\s*gb", hardware)
        if ram and (not needed or int(needed[1]) > int(ram[1])):
            return False
        if re.search("no gpu|cpu.only", limit) and ("gpu" in hardware or "vram" in hardware or not hardware):
            return False
    return True


def rank(node, items, req, usage, evidence):
    eligible = [i for i in items if compatible(node, i, req, usage)]
    # Check the actual aggregate budget below instead of V3's default-volume baseline.
    scoped = req.model_copy(update=dict(
        required_tasks=[], input_modalities=[], output_modalities=[], required_capabilities=[],
        monthly_budget_usd=None, deployment_type=None if req.deployment_type == "hybrid" else req.deployment_type,
    ))
    mode = MODES.get(req.priority, Mode.BALANCED)
    by_id = {i.offering_id: i for i in eligible}
    evidence = {oid: value for oid, value in evidence.items() if oid in by_id}
    candidates = recommend(eligible, scoped, mode, usage, benchmark_evidence=evidence)["candidates"]
    options = {}
    for c in candidates:
        i = by_id[c["offering_id"]]
        ev = c["benchmark_evidence"]
        latency = ev["mean_latency_ms"] if ev else i.latency_ms
        if latency is not None and latency > node.timeout_ms:
            continue
        cost = c["cost_estimate"]["api_cost_usd"]
        if cost is not None:
            cost = usage.requests_per_month * (1 + usage.retry_rate) * (
                usage.input_tokens_per_request * i.input_price_per_million
                + usage.output_tokens_per_request * i.output_price_per_million
            ) / 1e6
        elif i.deployment_type == "local" and i.free_tier_type == "local_execution":
            cost = 0.0  # self-hosted: infrastructure is entered once for the graph
        if (req.zero_api_budget or req.monthly_budget_usd == 0) and cost != 0:
            continue
        if req.monthly_budget_usd is not None and cost is None:
            continue
        quality_metric = next((name for name in ("f1", "accuracy", "exact_match", "schema_compliance",
                                                  "safe_checks_passed") if ev and ev.get(name) is not None), None)
        options[i.offering_id] = dict(
            id=i.offering_id, provider=i.provider_name, model=c["model"], model_id=i.model_id,
            deployment=i.deployment_type, hardware=i.hardware_requirements, latency_ms=latency,
            monthly_usd=cost, quality=c["criteria_scores"]["quality"] if ev else i.quality_index,
            quality_metric=quality_metric if ev else "catalog quality index" if i.quality_index is not None else None,
            uptime_percent=i.uptime_percent, benchmark=ev, score=c["score"], explanation=c["explanation"],
            capabilities=list(i.capabilities),
        )
    return options


def weighted(value, probability):
    if probability == 0:
        return 0
    return None if value is None else value * probability


def total(values):
    return None if None in values else sum(values)


def assign(n, choices, primary, frequency, fallback_template):
    other = next((v for k, v in choices.items() if k != primary), None)
    model = choices.get(primary)
    fallback = choices.get(n.fallback_id) if n.fallback_id else other if fallback_template else None
    p = 1 if n.fallback_probability is None else n.fallback_probability
    time = n.latency_ms if n.latency_ms is not None else model["latency_ms"] if model else None
    cost = model["monthly_usd"] if model else 0
    if fallback:
        time = total([time, weighted(fallback["latency_ms"], p)])
        cost = total([cost, weighted(fallback["monthly_usd"], p)])
    return dict(primary=model, alternative=other, fallback=fallback, frequency=frequency,
                latency_ms=time, monthly_usd=weighted(cost, frequency),
                failure=("Try fallback once, then stop for review." if fallback else
                         "Block release on rejection or timeout." if n.kind == "human" else
                         "Stop on timeout or invalid output; retain input for review."))


def families(assignments):
    primary = [a["primary"] for a in assignments.values() if a["primary"]]
    deployed = primary + [a["fallback"] for a in assignments.values() if a["fallback"]]
    locations = {m["deployment"] for m in deployed}
    types = {"custom"}
    if len({m["id"] for m in deployed}) == 1:
        types.add("single")
    if len({m["model_id"] for m in primary}) > 1:
        types.add("specialized")
    if locations <= {"local"}:
        types.add("local")
    if "hybrid" in locations or {"local", "cloud"} <= locations:
        types.add("hybrid")
    return types


def compare(graph, options, req, usage, pattern):
    """Keep diverse partial plans by deployment and model identity; cap combinatorial growth."""
    states = [({}, 0.0, 0.0)]
    sla = re.search(r"(\d+(?:\.\d+)?)\s*(ms|seconds?|s)\b", req.latency_requirement or "", re.I)
    for key in graph.order:
        n = graph.nodes[key]
        pool = options[key]
        ids = [n.offering_id] if n.offering_id else list(pool) if n.kind == "model" else [None]
        rows = {}
        for oid in ids:
            if oid == n.fallback_id and oid is not None:
                continue
            row = assign(n, pool, oid, graph.frequency[key], pattern == "fallback" and n.kind == "model")
            if pattern == "fallback" and n.kind == "model" and not row["fallback"]:
                continue
            rows[oid] = row
        groups = {}
        for previous, score, cost in states:
            for oid, row in rows.items():
                if pattern == "cascade" and oid and any(
                    previous[p]["primary"] and previous[p]["primary"]["model_id"] == row["primary"]["model_id"]
                    for p in graph.parents[key]
                    if any(e.target == key for e in graph.routes.get(p, []))
                ):
                    continue
                assignments = {**previous, key: row}
                price = total([cost, row["monthly_usd"]])
                if req.monthly_budget_usd is not None and (
                    price is None or price + usage.infrastructure_cost_usd > req.monthly_budget_usd
                ):
                    continue
                value = score + (row["primary"]["score"] if oid else 0) * graph.frequency[key]
                kinds = families(assignments)
                single_id = next((a["primary"]["id"] for a in assignments.values() if a["primary"]), None)
                signature = (tuple(sorted(kinds)), single_id if "single" in kinds else None)
                group = groups.setdefault(signature, [])
                group.append((assignments, value, price))
        states = []
        for group in groups.values():
            by_cost = lambda x: (x[2] is None, x[2], -x[1])
            strongest = sorted(group, key=lambda x: (-x[1], by_cost(x)))[:6]
            cheapest = sorted(group, key=by_cost)[:2]
            states.extend(strongest)
            states.extend(row for row in cheapest if row not in strongest)

    best = {}
    for assignments, score, cost in states:
        kinds = families(assignments)
        if req.deployment_type == "hybrid" and "hybrid" not in kinds:
            continue
        deployed = {a[f]["id"]: a[f] for a in assignments.values() for f in ("primary", "fallback") if a[f]}
        covered = {cap for a in assignments.values() if a["primary"] for cap in a["primary"]["capabilities"]
                   if not a["fallback"] or cap in a["fallback"]["capabilities"]}
        if not set(req.required_capabilities) <= covered:
            continue
        latency, path = graph.timing({k: a["latency_ms"] for k, a in assignments.items()})
        if sla and (latency is None or latency > float(sla[1]) * (1 if sla[2].lower() == "ms" else 1000)):
            continue
        count = len(deployed)
        # Decision utility, never an accuracy estimate.
        utility = score - 0.05 * max(0, count - 1)
        order = (-utility, count, cost is None, cost, latency is None, latency)
        if req.priority == "cost":
            order = (cost is None, cost, *order)
        if req.priority == "speed":
            order = (latency is None, latency, *order)
        for family in sorted(kinds):
            if family in best and order >= best[family][0]:
                continue
            best[family] = order, dict(
                assignments=assignments, monthly_usd=total([cost, usage.infrastructure_cost_usd]),
                latency_ms=latency, critical_path=path, utility=round(utility, 5),
                privacy="Local processing" if "local" in kinds else "External processing possible",
                hardware=[m["hardware"] or "Unknown" for m in deployed.values() if m["deployment"] != "cloud"],
                implementation=f"{len(assignments)} steps, {sum(map(len, graph.parents.values()))} dependencies",
                maintenance=f"{count} offerings, {len({m['provider'] for m in deployed.values()})} providers",
            )
    return best


def plan(draft: Draft, req: Requirements, items: list[CatalogItem], evidence_for):
    if not draft.nodes:
        nodes, edges, pattern = decompose(draft, req)
        draft = draft.model_copy(update=dict(nodes=nodes, edges=edges, template=pattern))
    graph = Graph(draft.nodes, draft.edges)
    usage = draft.usage
    if req.expected_request_volume and "requests_per_month" not in usage.model_fields_set:
        usage = usage.model_copy(update={"requests_per_month": req.expected_request_volume})
        draft = draft.model_copy(update={"usage": usage})
    options, warnings, tests = {}, [], []
    for n in draft.nodes:
        if n.latency_ms is not None and n.latency_ms > n.timeout_ms:
            invalid(f"{n.name}: assumed latency exceeds timeout.")
        if n.kind != "model" and (n.offering_id or n.fallback_id or n.benchmark_run_ids):
            invalid(f"{n.name}: only model nodes can use model settings.")
        if n.fallback_probability is not None and not n.fallback_id and (draft.template != "fallback" or n.kind != "model"):
            invalid(f"{n.name}: select a fallback before supplying its probability.")
        if n.offering_id and n.offering_id == n.fallback_id:
            invalid(f"{n.name}: fallback must be different from the primary.")
        evidence = evidence_for(n) if evidence_for and n.kind == "model" else {}
        pool = rank(n, items, req, usage, evidence) if n.kind == "model" else {}
        options[n.key] = pool
        for oid in (n.offering_id, n.fallback_id):
            if oid and oid not in pool:
                invalid(f"{n.name}: offering #{oid} is incompatible with the task, contracts or constraints.")
        if not pool and n.kind == "model":
            warnings.append(f"{n.name}: no eligible offering. Check capability, modalities, hardware and budget.")
        if n.kind == "model" and n.benchmark_run_ids and not any(v["benchmark"] for v in pool.values()):
            warnings.append(f"{n.name}: benchmark evidence covers no eligible offerings.")
        tests.append(f"{n.name}: verify {n.input_schema} → {n.output_schema} with representative and malformed inputs; simulate {n.timeout_ms} ms timeout.")
        if n.kind == "model" and (n.fallback_id or draft.template == "fallback"):
            tests.append(f"{n.name}: force primary failure; verify a single fallback and safe stop.")
    tests.extend(f"Exercise both outcomes of {e.source} → {e.target}: {e.condition}." for e in draft.edges if e.condition)
    if req.data_may_leave_local is False or req.deployment_type in ("offline", "local"):
        tests.append("Disable network access and verify all processing stays on device.")
    best = compare(graph, options, req, usage, draft.template)
    if any(len(v) > 1 for v in graph.parents.values()):
        tests.append("Delay one branch and verify the join waits for every active dependency.")
    if any(e.condition and e.probability is None for e in draft.edges):
        warnings.append("Unweighted routes count every branch. Enter route probabilities for expected usage.")
    if req.latency_requirement:
        tests.append(f"Measure end-to-end latency at expected concurrency against: {req.latency_requirement}.")
    tasks = {ALIASES.get(n.capability, n.capability) for n in draft.nodes if n.kind == "model"
             or n.capability in {"validation", "deduplication", "sort", "approval"}}
    if tasks & (TEXT_TASKS | {"structured_json_extraction"}):
        tasks.add("large_language_models")
    if req.deployment_type in ("local", "offline"):
        tasks.add("local_inference")
    missing = {ALIASES.get(t, t) for t in req.required_tasks} - tasks
    roots = {n.input_schema for n in draft.nodes if not graph.parents[n.key]}
    leaves = {n.output_schema for n in draft.nodes if n.key not in {e.source for e in draft.edges}}
    aliases = {"images": "image", "speech": "audio", "documents": "document", "pdf": "document"}
    if missing or any(aliases.get(m, m) not in actual for mods, actual in
                      [(req.input_modalities, roots), (req.output_modalities, leaves)] for m in mods):
        warnings.append("Graph does not cover all required tasks or boundary contracts: " + ", ".join(sorted(missing)))
        best.clear()
    alternatives = {k: best[k][1] for k in ("single", "specialized", "local", "hybrid", "custom") if k in best}
    winner = min(alternatives, key=lambda k: best[k][0], default=None)
    selected = winner if draft.architecture == "auto" else draft.architecture
    if selected not in alternatives:
        selected = None
        warnings.append("No feasible selection found. Review assignments, fallback availability, budget and latency constraints.")
    if selected:
        choice = alternatives[selected]
        if choice["monthly_usd"] is None:
            warnings.append("Monthly cost unknown: at least one active offering lacks comparable USD token pricing.")
        if choice["latency_ms"] is None:
            warnings.append("Latency unknown: benchmark the active steps or enter measured times in the editor.")
        if selected != winner:
            warnings.append(f"Selected {selected}; the advisor recommends {winner}. Exports use the selected design.")
        if choice["hardware"]:
            tests.append("Load the selected local models together on target hardware and measure peak RAM and VRAM.")
        if req.monthly_budget_usd is not None:
            tests.append(f"Replay peak traffic including retries and confirm total monthly cost ≤ ${req.monthly_budget_usd}.")
        for key, assignment in choice["assignments"].items():
            if assignment["primary"] and not assignment["primary"]["benchmark"]:
                tests.append(f"Benchmark {graph.nodes[key].name} on held-out examples before accepting {assignment['primary']['model']}.")
    assumptions = [
        "V3 scores weighted by route frequency; subtract 0.05 per additional offering. Prefer fewer integrations on ties.",
        "One call per model step; shared token counts per call. Retry rate affects cost. Enter all hosting, software and labor costs as monthly infrastructure.",
        "Conditional routes are exclusive when weighted; remaining probability stops. Unweighted routes all count. Joins wait for active inputs.",
        "Latency uses critical paths with mean step times. Fallback adds its probability × mean duration and cost; blank probability assumes every call.",
        "Quality and uptime are per offering. No end-to-end accuracy or reliability is inferred. Validate hardware, free tiers and capacity independently.",
        "Benchmark IDs default to the latest eligible owner run of the same task. Check dataset relevance. Manual latency overrides primary estimates.",
        "Bounded search may miss combinations. A single model reuses one offering across responsibilities.",
    ]
    if winner:
        choice = alternatives[winner]
        reason = (f"Recommend {winner}: {choice['maintenance']}, {choice['privacy'].lower()}. "
                  f"Best match found for {req.priority or 'balanced'} priority (decision utility {choice['utility']}).")
        if not any(a["primary"] for a in choice["assignments"].values()):
            reason = "Use deterministic software or human review only. The specified steps require no model calls."
        elif winner == "single":
            reason += " One offering covers all model tasks without an extra integration."
        elif "single" not in alternatives:
            reason += " No single offering satisfied all step and fallback constraints."
        else:
            reason += f" The single-offering alternative scored {alternatives['single']['utility']}."
    else:
        reason = "No feasible architecture found under the current constraints."
    return dict(draft=draft.model_dump(mode="json"), order=graph.order, alternatives=alternatives,
                recommended=winner, selected=selected, explanation=reason, warnings=warnings,
                tests=tests, assumptions=assumptions, catalog=catalog_snapshot(items),
                constraints=req.model_dump(exclude_none=True, exclude={"features", "objectives", "tech_stack",
                                                                      "existing_integrations"}))
