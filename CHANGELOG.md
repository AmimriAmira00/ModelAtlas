# Changelog

All notable changes to ModelAtlas are documented here.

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
