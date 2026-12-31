# ADR 0005: Deterministic-first Project Advisor (V3)

## Status

Accepted — V3.

## Context

V3 must recommend AI APIs and local models from project requirements without requiring a paid
AI API key or even a local LLM. Users import untrusted README/plain-text documents or fill in
structured forms, then compare candidates under hard constraints and a cost model. Ranking must
be reproducible, explainable and honest about missing measurements.

## Decision

1. **Deterministic-first pipeline.** Markdown/rule-based extraction (`app/projects/analysis.py`)
   and deterministic scoring (`app/projects/engine.py`) are always available. Optional AI adapters
   (`app/projects/llm.py`) are opt-in with `ENABLE_AI_ANALYSIS=false` by default.
2. **Untrusted imports.** Only validated UTF-8 `.md`, `.markdown` and `.txt` files up to
   `MAX_IMPORT_BYTES` (512 KB) with no null bytes are accepted. Fenced code and HTML comments are
   ignored during parsing; imported text is stored as data and never executed. Prompts/instructions
   embedded in documents are never treated as control instructions.
3. **Secret redaction and consent.** Before any external transmission, `redact_secrets()` masks
   common API key patterns. External Gemini calls additionally require explicit
   `consent_to_external=True`, `ENABLE_AI_ANALYSIS=true` and `GEMINI_API_KEY`. Local Ollama is the
   preferred adapter when enabled. Adapter output must satisfy a strict Pydantic schema (`AIExtractionOutput`);
   failures fall back to deterministic extraction with warnings.
4. **Evidence and clarification.** Every extracted requirement stores field, origin (`explicit` vs
   `inferred`), line number, section and snippet. Missing essential information and contradictions
   produce clarification questions; users edit and confirm a versioned profile before recommending.
5. **Hard constraints before scoring.** Capabilities, modalities, deployment, zero API budget,
   budget ceiling, data locality, hardware hints, licensing and required tasks filter or exclude
   offerings before ranking. Unknown critical constraints are surfaced, not silently assumed.
6. **Weighted scoring with explicit unknowns.**
   `Score = sum(weight × normalized_metric)` with nonnegative weights summing to 1. Missing
   normalized metrics contribute 0 to the literal score while `criteria_scores` keeps `null`,
   and `evidence_coverage` plus `uncertainty` report the fraction of weighted criteria supported
   by catalog evidence. `conditional_score` (known criteria re-normalized) is also reported so
   users can judge rankings under sparse measurements. Ties break deterministically by offering ID.
7. **Catalog snapshots.** Every recommendation records `catalog_snapshot.version`, offering count
   and a SHA-256 content hash, plus `scoring_version`, `extraction_version`, scoring config and
   candidates (included and excluded) so past analyses remain auditable and reproducible.
8. **Cost honesty.** Token/retry/infrastructure estimates use only documented prices. Unknown
   prices yield `null` costs and explicit uncertainty; unknown prices are never treated as free.

## Consequences

- The advisor works fully offline and with zero paid API calls; no LLM installation is mandatory.
- Rankings reflect the V1 verified catalog: latency, uptime, quality and integration-effort values
  are unknown until measured/documented, so coverage and uncertainty are prominent in results.
- Persistence uses six additional tables (`d4e5f6a7b8c9` + `e5f6a7b8c9d0`) scoped to `user.id`.
- V6 automatic multi-model task decomposition and V7 broader adapter orchestration remain future
  work; this ADR covers only the V3 adapters and single-profile recommendations.
