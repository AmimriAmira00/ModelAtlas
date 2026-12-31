# Architecture (V1)

## Overview

ModelAtlas V1 is a single FastAPI application backed by PostgreSQL. It separates business
logic, persistence, API routing and local administrative commands:

```text
Client (Swagger / HTTP) ──▶ app/main.py ──▶ app/catalog/routers.py
                                              │  (query params, pagination)
                                              ▼
                                       app/catalog/services.py
                                        │            │
                                        ▼            ▼
                             app/catalog/repositories.py   app/catalog/schemas.py
                                        │
                                        ▼
                             app/db/models/*  ──▶ PostgreSQL (Alembic)

Local admin operator ──▶ app/cli.py ──▶ app/catalog/services.py ──▶ PostgreSQL
```

## Data model

- **Provider** (`providers`): organization or local runtime, authentication type, URLs, unique slug.
- **Model** (`models`): distinct AI model with modalities, capabilities, license,
  `is_open_weight` (nullable), unique deterministic slug. A model is independent of providers.
- **Offering** (`offerings`): a concrete provider + model + version + deployment combination.
  Holds context window, languages, prices and pricing unit/currency, free-tier classification,
  rate limits, tool-calling, structured output, availability and verification time.
- **Category** (`categories`) + `model_categories` association: 12 canonical AI categories;
  models may belong to multiple categories.
- **Source** (`sources`): official documentation/pricing URL, type, retrieval time and
  verification status; unique URL.
- **Snapshot** (`snapshots`): polymorphic observation (`entity_type`, `entity_id`) recording a
  JSON payload, `observed_at`, `verification_status`, notes and an optional FK to `Source`.

All descriptive and quantitative fields that may be unknown are nullable. `NULL` is the single
representation of "unknown"; `0` is only stored when an official source explicitly documents
zero cost, and `false` is only stored when a capability or availability is explicitly denied.

## Layering and responsibilities

- `app/core`: `Settings` (pydantic-settings), controlled vocabularies (`StrEnum`), deterministic
  slugs, consistent error envelope and pagination helpers.
- `app/db`: declarative `Base`, portable `JSON`/`JSONB` and VARCHAR+CHECK enum column helpers,
  engine/session factories and FastAPI `get_db` dependency.
- `app/catalog/schemas.py`: Pydantic v2 input validation (`extra="forbid"`, URL and numeric
  constraints) and output DTOs.
- `app/catalog/repositories.py`: SQLAlchemy queries, joins and persistence only.
- `app/catalog/services.py`: CRUD rules, uniqueness checks, sorting, JSON-array filtering,
  serialization and provenance lookup.
- `app/catalog/routers.py`: public read-only HTTP surface.
- `app/catalog/seed.py`: declarative specs (`SOURCES`, `PROVIDERS`, `MODELS`, `OFFERINGS`) and
  idempotent upsert that preserves user edits and never deletes data.
- `app/cli.py`: local Typer commands for all catalog writes, including sources and snapshots.

## API conventions

- Prefix: `/api/v1`.
- List responses: `{items, total, page, page_size, pages}`.
- Detail responses include a `snapshots` array with `source_name` and `source_url`.
- Errors: `{"error": {"code", "message", "details"}}`; 404 for missing entities, 405 for
  unsupported methods, 409 for uniqueness conflicts, 422 for validation failures, 503 if the
  database is unreachable.
- CORS allows only the origins listed in `CORS_ORIGINS` and only GET/OPTIONS methods.

## Database types and migrations

Alembic maintains a single initial migration. String enums use `Enum(..., native_enum=False)`
with CHECK constraints and lowercase values; JSON columns use `JSONB` on PostgreSQL and plain
`JSON` on SQLite (test fallback). Timestamps are timezone-aware with `CURRENT_TIMESTAMP`
defaults. This keeps migrations portable while targeting PostgreSQL for real deployments.

## Security posture

No API keys, passwords or secrets are embedded in source or seed data. `.env` is gitignored;
`.env.example` contains only local database settings. Imported/external content is treated as
untrusted data and never executed. ModelAtlas does not make paid API calls.

## Testing strategy

`tests/conftest.py` runs Alembic migrations on an isolated database: `TEST_DATABASE_URL`
(PostgreSQL) when set, otherwise a temporary SQLite file. Synthetic fixtures live only in
`tests/fixtures.py` and never enter the production seed. The CLI is validated indirectly via
service CRUD tests, and OpenAPI inspection verifies that no write endpoints exist.
