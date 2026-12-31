# ADR 0002: Explicit Unknown Metadata and Provenance Snapshots

- **Status:** Accepted (V1)
- **Date:** 2026-12-31

## Context

Provider pricing, capabilities and availability change frequently. Fabricating or defaulting
missing values to `0`/`false` would mislead budget-constrained users and violate the project
rules on factual accuracy.

## Decision

- Every nullable catalog attribute uses `NULL` for unknown information; explicit `0` and
  `false` are stored only when officially documented.
- `sources` stores official URLs; `snapshots` records an observation of an entity with
  `observed_at`, `verification_status`, a JSON payload and an optional source FK.
- The seed system is declarative and idempotent: it inserts missing records and snapshots, and
  never overwrites existing user data.
- Free access is split into `permanent_free`, `temporary_trial`, `free_credits` and
  `local_execution` so free API tiers are not confused with trials or open weights.

## Consequences

- Positive: every seeded claim can be traced back to an official URL and observation date;
  unknown data is visibly unknown in API responses.
- Negative: some catalog entries have sparse pricing/capability fields until verified upstream
  documentation becomes available.
