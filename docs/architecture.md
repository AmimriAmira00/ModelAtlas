# Architecture (V2)

## Overview

ModelAtlas V2 is a single FastAPI application backed by PostgreSQL plus a React/TypeScript/Vite
single-page frontend. Domain logic is separated from persistence and HTTP routing:

```text
Browser (React SPA) ──HTTP /api/v1──> app/main.py
                                       │
        ┌──────────────────────────────┼──────────────────────────────┐
        ▼                              ▼                              ▼
 app/catalog/routers.py         app/auth/routers.py            app/workspace/routers.py
 (public GET)                   (register/login/me)            (bearer-protected personal data)
        │                              │                              │
        └──────────────┬───────────────┴──────────────┬───────────────┘
                       ▼                              ▼
               domain services                  auth.deps / admin.deps
        ┌──────────────┼───────────────┐
        ▼              ▼               ▼
 app/catalog/*   app/auth/service.py  app/workspace/routers.py
        └──────────────┴───────────────┘
                       ▼
             app/db/models/* ──> PostgreSQL (Alembic)

app/admin/routers.py (admin role + get_current_admin) ──> app/catalog/services.py
Local operator ──> app/cli.py ──> app/catalog/services.py / account creation
```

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
  env var name, notes). No secrets are stored in V2.

## Authentication and authorization

- Password hashing: `pbkdf2_sha256$390000$salt$digest` with random 16-byte salt and constant-time
  comparison; versioned format allows future rehash-on-login.
- Access tokens: HMAC-SHA256 signed base64url payload with `sub`, `role`, `iat`, `exp`, `type`.
  `SECRET_KEY` from env; default expiry 7 days (`ACCESS_TOKEN_EXPIRE_MINUTES`).
- `get_current_user` verifies signature/expiry and loads an active user. `get_current_admin`
  additionally requires `UserRole.ADMIN`.
- Every workspace query filters by `user.id` and ownership helpers return 404 for foreign IDs,
  preventing existence disclosure.
- Public catalog routes remain GET-only. Administrative catalog writes are only possible via
  local CLI or `/api/v1/admin/*` with an admin token.
- Full security trade-offs are documented in `docs/adr/0004-auth-and-workspace-v2.md`.

## Frontend architecture

- `frontend/src/api/client.ts`: typed fetch wrapper, query serialization, bearer token handling
  and structured error messages; `types.ts` defines API DTOs.
- `frontend/src/auth/AuthContext.tsx`: session bootstrap via `/auth/me`, login/register/logout.
- `frontend/src/components/`: persistent sidebar/topbar layout, `ProtectedRoute`, shared
  `Loading`/`Empty`/`ErrorBox`/`Unknown`/`BoolBadge` indicators.
- `frontend/src/pages/`: one component per implemented route; all catalog data comes from the
  backend API, never hardcoded mock data.
- `vite.config.ts` proxies `/api` to `127.0.0.1:8000` for local development.

## API conventions

- Prefix: `/api/v1`; list responses: `{items, total, page, page_size, pages}`.
- Errors: `{"error": {"code", "message", "details"}}`; 401 unauthenticated, 403 forbidden,
  404 not found, 405 method not allowed, 409 conflict, 422 validation failure, 503 DB unreachable.
- CORS allows origins from `CORS_ORIGINS` with GET/POST/PUT/PATCH/DELETE/OPTIONS and
  `Authorization`/`Content-Type` headers; `allow_credentials=False` (bearer tokens in headers).

## Database types and migrations

Portable helpers keep migrations working on PostgreSQL 17.4 and SQLite test fallback:
`Enum(..., native_enum=False)` + CHECK constraints, `JSON().with_variant(JSONB(), "postgresql")`,
timezone-aware timestamps with `CURRENT_TIMESTAMP` defaults. Migrations:
`b6c00634879d` (V1 catalog) → `c1d2e3f4a5b6` (V2 users/workspace).

## Security posture

No API keys, passwords or secrets in source or seed data; `.env` gitignored; secrets never logged
or returned in API responses. Imported/external content is untrusted and never executed.
ModelAtlas does not make paid API calls. Real credential storage is deferred until the vault
design (`docs/credential-vault-design.md`) is reviewed and approved.

## Testing strategy

- Backend: `tests/conftest.py` migrates an isolated PostgreSQL (`TEST_DATABASE_URL`) or
  temporary SQLite database; synthetic fixtures only in `tests/fixtures.py`. Covers catalog
  relationships, migrations, CRUD, search/filters, pagination, unknown metadata, admin
  protection, authentication, token expiry, workspace CRUD and cross-user isolation.
- Frontend: Vitest + Testing Library (`frontend/src/test/`) covers routing/protected redirects,
  token storage and real API-client HTTP integration with mocked fetch.
