# Changelog

All notable changes to ModelAtlas are documented here.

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
