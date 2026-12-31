# Changelog

All notable changes to ModelAtlas are documented here.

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
