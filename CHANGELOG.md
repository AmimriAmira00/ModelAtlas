# Changelog

All notable changes to ModelAtlas are documented here.

## [8.0.0] - 2027-01-01 — release candidate

- Added Docker Compose, Caddy, Redis request limits, readiness checks, structured request events
  and Prometheus metrics. Separated benchmark and scheduled worker roles.
- Migration `bf802e98bb21` adds session invalidation and queue indexes. Logout revokes all
  account sessions. Existing password hashes upgrade on successful login.
- Restricted private revisions and benchmark sharing, added queue bounds and hardened configuration.
- Reduced offering-page and discovery database work; split large UI routes and updated development tools.
- Added recovery drills, Playwright, CI, operational guides and a release assessment.

## [7.0.0] - 2027-01-01

- Added pgvector search, local embedding adapters, exact filters and a source-cited assistant.
- Extended the V5 worker with incremental indexing, optional official collectors and alert delivery.
- Added administrator review, change history, freshness indicators and private impact notifications.
- Migration `91f00e55e4c4` requires pgvector and adds five tables plus verified community and
  unavailable offering states. Remote collection and email default to disabled.

## [6.0.0] - 2027-01-01

- Added the private workflow architect, deterministic decomposition, bounded DAG validation,
  V3 node ranking, eligible V5 evidence, route and fallback estimates and architecture comparisons.
- Added React Flow editing, version history, failure-handling guidance, validation tests and
  saved Markdown, Mermaid and JSON exports. No execution service or autonomous agents.
- Migration `52d744285190` adds workflows, versions, nodes and edges. Existing data is unchanged.

## [5.0.0] - 2026-12-31

### Added

- Private benchmark definitions and immutable run snapshots for classification, structured JSON,
  information extraction and non-executing coding checks.
- Deterministic mock, Ollama, Gemini and configurable OpenAI-compatible provider adapters.
  Credentials are environment-injected only; no browser key input or credential persistence.
- Explicit execution confirmation, conservative token/request/cost preflight, deployment/run caps,
  unknown external pricing fail-closed, and per-request limit rechecks.
- Durable PostgreSQL-backed benchmark jobs with separate worker process, concurrency bounds,
  progress, cancellation, heartbeats, bounded retries and safe error codes.
- Reproducible run hashes, per-sample results and deterministic accuracy, precision/recall/F1,
  JSON/schema, latency, token, cost and execution-failure metrics.
- Comparable completed-run evidence in V3 recommendations; untested offerings retain unknown
  benchmark measurements.
- Allowlisted sanitized community summary submission through existing moderation.
- Benchmark API/UI and migrations `ccf4d9aae09d` and `7f3cce0148cb`.

### Preserved

- All V1–V4 behavior. Benchmark calls are never autonomous; generated code is never executed.

## [4.0.0] - 2026-12-31

### Added

- Community contributions for API/free-tier/local discoveries, integrations, project experiences
  and catalog correction proposals, with provider/model/offering references, source links,
  categories, normalized tags, instructions, limitations and observation dates.
- Pending/approved/rejected/removed workflow, owner editing/removal, immutable contribution
  revision snapshots and admin moderation decisions/history.
- Public community search/filter by text, provider, model, capability, category, deployment, tag,
  publication date and verification label; popularity sorting explicitly does not indicate quality.
- One-account contribution votes, comments, abuse/stale reports, subjective provider/model/offering
  reviews and unique helpful-review indicators.
- Private saving of approved discoveries into user-owned collections.
- Explicit public collection publication snapshots with selected offerings and separate public
  metadata; private collections remain private until published and can be unpublished.
- Output/content validation, HTML/control-character stripping, common secret-pattern detection,
  safe HTTP(S) source URLs, per-user rate limits and owner/moderator authorization.
- Admin moderation dashboard and APIs. Catalog corrections remain proposals; moderator decisions
  never directly overwrite verified catalog facts.
- Alembic migration `2ad0efdd17d2` adding community contributions/revisions/votes/comments/reviews/
  reports/moderation, public collection snapshots and private saved-discovery membership.
- Community and moderation frontend pages, collection publication controls and typed API client.

### Preserved

- V1 catalog and seed facts; V2 auth/workspace; V3 private projects, extraction and recommendation
  behavior. No benchmark execution system was introduced.

## [3.0.0] - 2026-12-31

### Added

- Private versioned projects: create, edit description, archive/restore, delete, save structured
  requirements, inspect evidence/profile history and previous analyses. All queries are scoped by
  `user.id` and foreign IDs return 404.
- Manual descriptions, structured requirement forms, and validated `.md`/`.markdown`/`.txt`
  imports (UTF-8, no null bytes, max 512 KB). Imported content is untrusted and never executed.
- Deterministic Markdown/rule-based extraction with line/section/snippet evidence, explicit vs
  inferred origins, missing-field and contradiction detection, and clarification questions.
- Optional interchangeable AI-assisted adapters (local Ollama, configurable external Gemini),
  disabled by default (`ENABLE_AI_ANALYSIS=false`), with strict Pydantic output validation, secret
  redaction and explicit consent before external transmission. Embedded instructions cannot control
  behavior; the app works fully without any LLM.
- Deterministic multi-criteria engine: hard constraints first (capabilities, modalities,
  deployment, budget/zero API budget, privacy, hardware, licensing, tasks), unknown critical
  constraint disclosure, normalized comparable metrics, `Score = sum(weight × normalized metric)`
  with nonnegative normalized weights, explicit `null` missing measurements, evidence
  coverage/uncertainty and stable tie-breaking. Eight modes plus custom weights.
- Recommendation results with provider/model/version, deployment, score, coverage, explanation,
  advantages, limitations, pricing/docs links, alternatives, exclusion reasons and a minimal
  project-specific validation plan; catalog snapshot hash and scoring version recorded.
- Cost calculator (input/output tokens, requests/month, retries, infrastructure) that never
  assumes unknown prices are free; side-by-side comparison endpoint and UI.
- Frontend Projects and Project Detail pages, typed V3 API client and Vitest API tests.
- Alembic migrations `d4e5f6a7b8c9` (projects, project_profiles, imported_evidence,
  scoring_configs, recommendations, recommendation_candidates) and `e5f6a7b8c9d0` (candidate
  display fields). See `docs/adr/0005-deterministic-project-advisor-v3.md`.

### Preserved

- All V1 catalog tables, official-source seed, provenance snapshots, search/filtering and CLI;
  all V2 authentication, roles, workspace data, API contracts and frontend pages.

## [2.0.0] - 2026-12-31

### Added

- React + TypeScript + Vite frontend with persistent sidebar, global search, light/dark themes,
  responsive layout, reusable cards, loading/empty/error states and accessible forms.
- Pages: discovery dashboard, provider/model directories and details, offering detail with
  offering comparison, login, registration, personal workspace, collections, bookmarks,
  private notes and account settings.
- Authentication: unique emails, PBKDF2-HMAC-SHA256 password hashing, expiring HMAC-signed bearer
  tokens, protected routes, `user`/`admin` roles, admin catalog write endpoints and CLI
  `user create-admin`. See `docs/adr/0004-auth-and-workspace-v2.md`.
- Personal workspace data isolated by user: collections, multi-collection offering membership,
  bookmarks, notes, custom tags, saved-offering search and non-secret API configuration library.
- Credential vault design document (`docs/credential-vault-design.md`); no real secrets stored.
- Alembic migration `c1d2e3f4a5b6` adding `users`, `collections`, `collection_items`,
  `bookmarks`, `notes`, `user_tags`, `offering_tags` and `api_configurations`.
- Backend integration tests and Vitest frontend/API integration tests.

### Preserved

- All V1 catalog tables, official-source seed, provenance snapshots, search/filtering, pagination,
  error envelope and local CLI management commands.

## [1.0.0] - 2026-12-31

### Added

- Permanent project instructions in `AGENTS.md`.
- FastAPI backend with `/api/v1` read endpoints for providers, models, offerings, categories and
  health, plus Swagger UI / ReDoc / OpenAPI schema.
- Relational PostgreSQL schema managed by Alembic: `providers`, `models`, `offerings`,
  `categories`, `model_categories`, `sources`, `snapshots`; FKs, unique slugs, indexes and
  CHECK-backed string enums.
- Nullable metadata throughout: unknown values remain `NULL` and are never coerced to `0` or
  `false`. Free API tiers, temporary trials, free credits and local execution are distinct types.
- Modular architecture: `app/core`, `app/db`, `app/catalog`, `app/cli.py`, `app/main.py`.
- Protected administrative writes via local Typer CLI (`python -m app.cli`); no public write
  endpoints.
- Idempotent, official-source-backed seed system with `Source` and `Snapshot` provenance.
- Search, combined filtering, sorting, pagination and consistent structured error responses.
- Environment-based config, `.env.example`, `requirements.txt`, pytest suite and V1 docs.

### Notes

- Verified with PostgreSQL 17.4 and pytest. No paid AI API key is required.
