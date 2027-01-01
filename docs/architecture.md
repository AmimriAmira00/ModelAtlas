# Architecture (V8)

## Overview

ModelAtlas V8 remains a modular FastAPI application backed by PostgreSQL plus a
React/TypeScript/Vite single-page frontend. V5 adds a separately operated benchmark worker.
Community submissions are stored separately from verified catalog facts:

```text
Browser (React SPA) ──HTTP /api/v1──> app/main.py
                                        ├── catalog/auth/workspace/projects/community routers
                                        ├── workflows → planner → snapshots and reports
                                        ├── discovery → public projection + pgvector → cited answers
                                        └── app/benchmarks/routers.py ──> PostgreSQL job queue
                                                                              │
                                                        python -m app.benchmarks.worker
                                                                              │
                                                        mock/Ollama/Gemini/OpenAI-compatible

Project advisor: analysis.py → deterministic engine.py → project service → PostgreSQL
All ORM models and schema changes: app/db/models/* → Alembic → PostgreSQL

Local operator ──> app/cli.py ──> app/catalog/services.py / account creation
```

`app/community/routers.py` implements public discovery, authenticated contributions/interactions,
private collection membership/publication and admin moderation. `app/community/security.py`
centralizes content checks and rate limits. Community records reference catalog rows but never
write catalog facts.

## Data model

### Catalog (V1, preserved)
- **Provider**, **Model**, **Offering**, **Category** + `model_categories`, **Source**, **Snapshot**.
- All uncertain fields are nullable; `NULL` always means unknown.

### Accounts and personal workspace (V2, migration `c1d2e3f4a5b6`)
- **User**: unique normalized email, PBKDF2 password hash, display name, `user_role`
  (`user`/`admin`), active flag.
- **Collection** + **CollectionItem**: private named collections; unique `(user_id, name)` and
  `(collection_id, offering_id)`; an offering may be saved in many collections.
- **Bookmark**: unique `(user_id, offering_id)`.
- **Note**: private text notes optionally attached to an `offering_id` (`ON DELETE SET NULL`).
- **UserTag** + **OfferingTag**: private custom tags with unique names per user and unique
  user/offering/tag links.
- **ApiConfiguration**: private non-secret metadata (provider, model, endpoint, docs URL,
  env var name, notes). No secrets are stored.

### Projects and advisor (V3, migrations `d4e5f6a7b8c9` + `e5f6a7b8c9d0`)
- **Project**: user-owned name, editable description, `active`/`archived` status, timestamps,
  `archived_at`; all queries scoped by `user.id`.
- **ImportedEvidence**: raw untrusted text, filename/type/size, `extraction_version`, structured
  evidence items with field/origin/line/section/snippet, missing fields, contradictions,
  `ai_assisted` flag and warnings.
- **ProjectProfile**: immutable versioned requirement snapshot (`version` per project),
  `explicit`/`inferred`/`user`/`ai_assisted` origin, `confirmed` flag, structured `Requirements`,
  missing fields, contradictions, clarification questions.
- **ScoringConfig**: normalized weights (sum 1, nonnegative), `scoring_version`, optional usage
  assumptions and mode.
- **Recommendation**: links project, confirmed profile and scoring config; stores `mode`,
  `scoring_version`, `catalog_snapshot_json` (version, offering count, SHA-256 content hash) and
  `summary_json` (unknown critical constraints, uncertainty note, validation plan).
- **RecommendationCandidate**: per-offering included/excluded result with rank, score, criteria
  scores, evidence coverage, explanation, advantages, limitations, cost estimate, alternatives,
  exclusion reasons and cached display fields (provider/model/deployment/pricing/docs links).

### Community (V4, migration `2ad0efdd17d2`)
- **Contribution**: owner, kind, moderation state, independent verification label, text, optional
  provider/model/offering FKs, source URL, category/tag JSON, integration instructions, observed
  limitations/date and optional proposed correction.
- **ContributionRevision**: immutable numbered JSON snapshot for initial content, owner edits and
  owner removals. Moderator decisions are separately auditable.
- **ContributionVote**: unique `(contribution_id, user_id)`, check-constrained `-1/+1`.
- **CommunityComment**, **CommunityReview**, **ReviewHelpful**: discussion, moderated subjective
  1–5 reviews (provider/model/offering targets) and unique helpful indicators.
- **ContributionReport** + **ModerationAction**: stale/inaccurate/abuse/secret reports, moderator
  decisions and decision history.
- **CollectionContribution**: private saved-discovery membership in a user's collection.
- **CollectionPublication** + **CollectionPublicationItem**: explicit public projection with a
  separate public title/description and selected catalog offering IDs. Public reads do not serialize
  the private `Collection` row or other workspace/project objects.

## Authentication and authorization

- Password hashing: `pbkdf2_sha256$600000$salt$digest` with random 16-byte salt, constant-time
  comparison and upgrade on successful login for legacy 390,000-iteration hashes.
- Access tokens: signed payloads with subject, role, issue/expiry, type and session version.
  The active role is read from PostgreSQL. Logout increments the account version atomically.
  Compose sets a 60-minute expiry; native defaults to seven days. See [security](security.md).
- `get_current_user` verifies signature/expiry and loads an active user. `get_current_admin`
  additionally requires `UserRole.ADMIN`.
- Every workspace and project query filters by `user.id` and ownership helpers return 404 for
  foreign IDs, preventing existence disclosure.
- Community owners edit/remove only their own content. Anonymous reads expose only approved
  contributions/reviews and explicit public collection projections. Moderator actions require the
  existing `get_current_admin` dependency.
- Public catalog routes remain GET-only. Administrative catalog writes are only possible via
  local CLI or `/api/v1/admin/*` with an admin token.
- Full V2 security trade-offs are documented in `docs/adr/0004-auth-and-workspace-v2.md`.

## Project advisor pipeline (V3)

1. **Input**: structured requirements form, manual description or validated file upload.
   Only UTF-8 `.md`, `.markdown`, `.txt` up to `MAX_IMPORT_BYTES` (512 KB) with no null bytes
   are accepted. Code fences and HTML comments are ignored during parsing; content is never executed.
2. **Extraction**: `analysis.py` parses Markdown headings/lines, emits requirements with
   `explicit` vs `inferred` provenance and evidence locations, detects missing essential fields and
   contradictions, and builds clarification questions. Optional `llm.py` adapters (local Ollama,
   external Gemini) are disabled by default (`ENABLE_AI_ANALYSIS=false`), require strict Pydantic
   structured output, redact secrets via `redact_secrets()`, and require explicit
   `consent_to_external=True` before external transmission. Embedded instructions are treated as
   plain text, never control instructions.
3. **Confirmation**: users answer clarifications and confirm a versioned profile before
   recommendations are generated.
4. **Hard constraints**: `engine.py` evaluates required tasks/capabilities, modalities, deployment,
   zero API budget, budget ceiling, data locality, hardware notes and licensing before scoring;
   excluded candidates keep their reasons and unknown critical constraints are surfaced.
5. **Scoring**: comparable metrics from verified catalog snapshots are normalized to `[0, 1]`;
   `Score = sum(weight × normalized_metric)` with nonnegative weights summing to 1. Missing
   normalized metrics contribute 0 to the literal score but stay `null` in `criteria_scores`;
   `evidence_coverage`, `uncertainty` and `conditional_score` disclose sparse evidence. Ties break
   by offering ID for deterministic output. Modes: `zero_api_budget`, `balanced`, `quality_first`,
   `speed_first`, `privacy_first`, `local_only`, `hybrid`, `production_reliability`; custom weights
   are supported.
6. **Cost and comparison**: `estimate_cost()` uses documented prices only (never assumes unknown
   prices are free) and includes tokens, requests/month, retries and infrastructure costs.
   `/compare` returns side-by-side breakdowns; each candidate records cheaper/local alternatives.
7. **Persistence and audit**: every recommendation stores catalog snapshot hash and scoring version,
   plus all included and excluded candidates. See `docs/adr/0005-deterministic-project-advisor-v3.md`.

## Community pipeline (V4)

1. Authenticated submissions are field-limited and catalog references are checked for existence
   and consistency. Category slugs must match catalog categories.
2. `clean_text()` strips HTML tags/control characters and rejects common credential patterns.
   Source URLs must be HTTP(S) and cannot contain embedded credentials. Contribution, comment,
   review and report creation have per-user hourly limits; duplicate titles/open reports are
   rejected.
3. Contributions and reviews start `pending`; only admin moderation can approve/reject/remove.
   Owner edits create immutable numbered revisions and return the submission to pending review.
4. User reviews are always labelled subjective. A supplied official-source link is labelled
   `source_linked`, not independently verified. Popularity represents community activity, not model
   quality. Catalog corrections remain proposals; moderation never writes catalog facts.
5. Published collections use a separate allowlist object containing a user-supplied public title,
   public description and selected offerings. Unpublishing removes that public projection while
   preserving the private collection.

## Benchmark laboratory (V5)

1. Authenticated owners create private benchmark definitions and test cases for classification,
   structured JSON, information extraction or safe coding checks. Credential-like strings are
   rejected. Expected outputs are not sent to providers.
2. Isolated adapters support deterministic mock, Ollama, Gemini and configured OpenAI-compatible
   endpoints. Provider credentials are server environment variables only; no credentials are
   accepted from the browser or saved in the database.
3. The estimate endpoint performs token/request/spend preflight. Every run requires explicit user
   confirmation. External execution is blocked unless input and output prices are configured.
   Token estimates use a byte heuristic and are not billing guarantees.
4. `benchmark_jobs` is a durable database queue claimed with `SKIP LOCKED`. A separately started
   worker supports bounded concurrency, progress, cancellation, heartbeat and bounded retries:
   `python -m app.benchmarks.worker`. The API process does not execute provider calls.
5. Run configuration and dataset snapshots are hashed. Deterministic evaluators distinguish
   execution failures from incorrect answers. Coding checks only compare source text; no code is
   compiled, imported or executed. Subjective/provider claims are not treated as ground truth.
6. Recommendation evidence requires completed runs matching task, dataset hash, prompt and
   evaluator. Untested offerings remain unknown for benchmark-derived measurements.
7. Community publishing builds an allowlisted aggregate-only projection. Prompts, cases, expected
   values, raw generations, project identifiers and credentials are excluded; contributions enter
   the existing moderation queue.

## Operations (V8)

Caddy serves static React assets and proxies `/api`, Swagger and the OpenAPI schema. Only the
proxy publishes an application port. `app/core/operations.py` generates request IDs, applies
Redis counters and emits bounded metrics. Redis holds expendable rate counters. PostgreSQL
remains authoritative for accounts, facts, jobs, alerts and private data. No cached search
results bypass a new eligibility and authorization check. The server uses pre-ping, a five
connection pool and five overflow slots per process by default.

The migrate container gates API, scheduler and worker startup. All share one Python image;
workers use `WORKER_ROLE=benchmark` or `scheduler`, while `combined` preserves native behavior.
A local heartbeat and service health probes complement durable job state. See
[ADR 0010](adr/0010-operations.md) and [deployment](deployment.md).

## Discovery (V7)

`app/discovery/index.py` projects only live public catalog records, verified source snapshots,
approved verified discoveries and approved integration examples. Removed, disputed, stale and
pending contributions are excluded. Only public keys, fingerprints, 768-dimensional embeddings,
model version and indexing time persist in `search_documents`. A changed fingerprint or model
digest invalidates a vector immediately; indexing removes withdrawn rows. PostgreSQL advisory
locking serializes rebuilds. SQLite tests use JSON vectors and a dot product.

`search.py` combines term coverage (55%) with positive cosine similarity (45%). Optional
reranking rewards exact phrases and discounts stale evidence. A match uses its highest-scoring
linked document. Operational constraints exclude candidates regardless of score. Numeric budgets
use V3 USD token pricing and usage; unknown or unsupported pricing fails a hard budget. Local
execution uses the supplied infrastructure assumption. A listed free tier has no implied quota.
The assistant renders catalog fields, cited excerpts, age and caveats using templates; strings
are treated as inert data. V3 profiles are owner-scoped and never embedded. Public directory and
project recommendation routes have no inference dependency.

`refresh.py` runs in a separate thread of the V5 worker every 15 seconds. `refresh_jobs`
uses row locks, skip-locked claims and ten-minute leases. Failures retry after five minutes,
then 30, then the configured interval; throttling delays at least a day. Collection is opt-in.
Fixed HTTPS origins, public-address checks, pinned connections with certificate validation,
no redirects, content-type checks and byte/time limits bound remote access. `catalog_observations`
retains proposals and previous values. Identical observations are skipped, newer ones supersede
pending versions, and acceptance checks for intervening edits. Accepted observations create
V1 source snapshots. Source disappearance is a review signal only.

Catalog service edits and approved changes call `impact.py` in the same transaction.
Bookmarks, included recommendation candidates and saved primary/fallback assignments establish
impact. `alert_preferences` enables channels explicitly; `change_alerts` deduplicates per user
and observation. Similar offerings share deployment, capabilities and known licensing constraints;
users must recheck their own budget and hardware. Saved designs remain frozen.
See [ADR 0009](adr/0009-discovery.md).

## Workflow architect (V6)

- `app/workflows/service.py` resolves an owned, confirmed V3 profile or extracts constraints
  from a description. `templates.py` recognizes a bounded English task vocabulary and retains
  simple requests as one step. `graph.py` validates both generated and manually authored graphs.
  Profiles are authoritative for structured constraints. Review extracted assumptions and
  adjust templates for ambiguous language, ordering or missing responsibilities.
- Steps expose a named input and output type (`text`, `json`, `audio`, `image`, `video`,
  `document`, `vector`). Each incoming dependency must match; add an explicit transformation
  for changes of type. These contracts check type identity, not arbitrary JSON Schema subtyping.
  All references must exist and edges must be unique. Python `TopologicalSorter` rejects cycles.
  Independent roots run conceptually in parallel. Human and deterministic steps carry explicit
  contracts and no model assignments. Approval, dispatch, lookup and validation are design roles.
- `planner.py` screens catalog availability, capability, modality, context, hardware and timeout,
  then uses V3 `recommend` per model step. Graph-level constraints cover total budget, numeric
  latency bounds and deployment mix. Explicit primary and fallback pins constrain every alternative.
  Per-step V5 IDs go through the existing ownership, task, prompt, evaluator and dataset checks.
  Without IDs, the newest catalog-matched, successful non-mock run among the 50 most recent
  completed owner runs for that task supplies evidence. A task match alone cannot establish
  dataset relevance. Run IDs and aggregate evidence are frozen; no prompts or cases are copied.
- Candidate families: one offering reused across steps; distinct primary models; local processing;
  combined local and cloud or a hybrid offering; and an unrestricted mix for manual designs.
  Families may overlap. Bounded search retains high-scoring and low-cost partial assignments.
  The comparison sums route-weighted V3 decision scores and deducts 0.05 per additional offering
  as a maintenance preference. Cost or speed priority sorts by that estimate first. Quality and
  uptime remain separate per-offering evidence. The engine does not infer joint accuracy.
- Monthly cost sums V3 USD token costs per model call, weighted by reach probability, with
  retry allowance and one shared infrastructure amount. Explicit self-hosted local execution
  has no API fee; supply hardware, deterministic services and human costs as overhead.
  Unsupported prices and missing latency propagate as unknown. A numeric budget or latency
  bound excludes designs whose corresponding estimate is unknown. Estimates exclude queueing,
  network overhead outside recorded times, free-tier quota modeling and contention.
- Conditional outgoing edges with supplied probabilities are exclusive per source, sum to at
  most one, and are independent across sources. Unused probability skips those branches.
  Without weights every branch counts. Joins wait for all active parents. For each scenario
  finish time = longest active parent finish + node duration. Weight scenario maxima by
  probability; show the longest reachable path. One fallback adds its probability times
  cost and duration (default probability one). Applying mean durations before parallel maxima
  is an approximation. Limits: 32 steps, 96 edges and 256 route combinations.
- `workflows` owns ordered `workflow_versions`; a version stores a complete report plus
  `workflow_nodes` (specification and assignment JSON) and `workflow_edges` with composite
  foreign keys to same-version endpoints. PostgreSQL locks the parent during version allocation.
  Snapshots survive later catalog/profile changes. Exports use only the saved version.
  The architecture decision is documented in [ADR 0008](adr/0008-workflow-architect.md).

## Frontend architecture

- `frontend/src/api/client.ts`: typed fetch wrapper, query serialization, bearer token handling,
  multipart upload support and structured error messages; `types.ts` defines API DTOs.
- `frontend/src/auth/AuthContext.tsx`: session bootstrap via `/auth/me`, login/register/logout.
- `frontend/src/components/`: persistent sidebar/topbar layout (with Projects, Benchmarks and Community navigation),
  `ProtectedRoute`, shared `Loading`/`Empty`/`ErrorBox`/`Unknown`/`BoolBadge` indicators.
- `frontend/src/pages/`: V3 Projects pages, V4 Community and admin Moderation pages, V5 Benchmarks,
  collection publication controls and a lazy-loaded React Flow workspace for V6.
- `vite.config.ts` proxies `/api` to `127.0.0.1:8000` for local development.

## API conventions

- Prefix: `/api/v1`; list responses: `{items, total, page, page_size, pages}` (catalog/workspace).
- Errors: `{"error": {"code", "message", "details"}}`; 401 unauthenticated, 403 forbidden,
  404 not found, 405 method not allowed, 409 conflict, 413 upload too large, 422 validation
  failure, 503 DB unreachable.
- CORS allows origins from `CORS_ORIGINS` with GET/POST/PUT/PATCH/DELETE/OPTIONS and
  `Authorization`/`Content-Type` headers; `allow_credentials=False` (bearer tokens in headers).

## Database types and migrations

Portable helpers keep migrations working on PostgreSQL 17.4 and SQLite test fallback:
`Enum(..., native_enum=False)` + CHECK constraints, `JSON().with_variant(JSONB(), "postgresql")`,
timezone-aware timestamps with `CURRENT_TIMESTAMP` defaults. Migrations:
`b6c00634879d` (V1 catalog) → `c1d2e3f4a5b6` (V2 users/workspace) →
`d4e5f6a7b8c9` (V3 projects/advisor) → `e5f6a7b8c9d0` (candidate display fields) →
`2ad0efdd17d2` (V4 community) → `ccf4d9aae09d` (benchmark definitions/runs/jobs/results) →
`7f3cce0148cb` (benchmark evidence on recommendation candidates) → `52d744285190` (workflow snapshots)
→ `91f00e55e4c4` (pgvector and discovery) → `bf802e98bb21` (session generation and queue indexes).

## Security posture

No API keys, passwords or secrets in source or seed data; `.env` gitignored; secrets never logged
or returned in API responses. Imported/external content is untrusted and never executed; secrets
are redacted before optional external adapter calls and external transmission requires consent.
Community text is treated as untrusted plain text, credential-scanned, rate-limited and moderated
before public visibility. Public collection objects are explicit selected-offering projections;
private collection descriptions, notes, projects and API configurations are not included.
ModelAtlas never makes automatic paid API calls. V5 credentials are environment-injected only;
credential storage remains deferred until `docs/credential-vault-design.md` is approved. Every
paid benchmark run needs explicit confirmation and known prices; unknown cost fails closed.

## Testing strategy

- Backend: `tests/conftest.py` migrates an isolated PostgreSQL (`TEST_DATABASE_URL`) or
  temporary SQLite database; synthetic fixtures only in `tests/fixtures.py`. Covers catalog
  relationships, migrations, CRUD, search/filters, pagination, unknown metadata, admin
  protection, authentication, token expiry, workspace CRUD/cross-user isolation, README parsing,
  extraction evidence, missing info/contradictions, secret redaction, no-LLM operation, weight
   validation, hard constraints, deterministic ranking, cost formulas and project ownership;
   community publication privacy, ownership, votes, comments, reports, moderation permissions,
    revision history, secret rejection, reviews and catalog-correction non-mutation. V5 covers
    deterministic evaluation, adapters, preflight, ownership, worker results and sanitized sharing.
- Frontend: Vitest + Testing Library (`frontend/src/test/`) covers routing/protected redirects,
  token storage and real API-client HTTP integration (including V3 advisor and V4 community flows)
  with mocked fetch.
