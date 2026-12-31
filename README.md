# ModelAtlas — V3: Intelligent Project Advisor

ModelAtlas helps developers discover, organize, compare, evaluate, select and combine AI APIs and
local models according to their project requirements. It is designed for students, independent
developers and engineers with limited budgets, and requires **no paid AI API key** to run.

Version 3 adds private, versioned projects, README/plain-text import with evidence locations,
clarifications and requirement confirmation, a deterministic multi-criteria recommendation engine,
cost estimation and side-by-side comparison. All V1 catalog and V2 auth/workspace behavior, data
and API contracts are preserved.

## Requirements

- Python 3.12+ (3.10+ also supported)
- PostgreSQL 14+ (verified on PostgreSQL 17.4)
- Node.js 20+ and npm (for the frontend)
- pip
- Optional: local [Ollama](https://ollama.com/) for AI-assisted extraction, or a Gemini API key
  with explicit consent for external transmission. Neither is required.

## Installation on Windows (PowerShell)

```powershell
cd C:\Users\amira\OneDrive\Bureau\ModelAtlas
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set `DATABASE_URL`, `TEST_DATABASE_URL` and a long random `SECRET_KEY`:

```dotenv
DATABASE_URL=postgresql+psycopg://modelatlas:modelatlas@localhost:5432/modelatlas
TEST_DATABASE_URL=postgresql+psycopg://modelatlas:modelatlas@localhost:5432/modelatlas_test
SECRET_KEY=change-me-in-env
CORS_ORIGINS=http://localhost:8000,http://127.0.0.1:8000,http://localhost:5173,http://127.0.0.1:5173
ENABLE_AI_ANALYSIS=false
```

Create the role and databases once with `psql`:

```powershell
psql -U postgres -c "CREATE ROLE modelatlas LOGIN PASSWORD 'modelatlas';"
psql -U postgres -c "CREATE DATABASE modelatlas OWNER modelatlas;"
psql -U postgres -c "CREATE DATABASE modelatlas_test OWNER modelatlas;"
```

Migrate, seed and start the backend:

```powershell
alembic upgrade head
alembic check
python -m app.cli seed
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Start the frontend in a second PowerShell window:

```powershell
cd C:\Users\amira\OneDrive\Bureau\ModelAtlas\frontend
npm install
npm run dev
```

Open http://127.0.0.1:5173. Vite proxies `/api` to `http://127.0.0.1:8000`, so no CORS
changes are required for local development. Swagger docs remain available at
http://127.0.0.1:8000/docs.

### Optional: create an administrator account

```powershell
python -m app.cli user create-admin --email admin@example.com
```

The command prompts for the password (hidden) and never logs it. Admin accounts can also use
authenticated `/api/v1/admin/*` catalog write endpoints; regular users receive 403 and
unauthenticated requests receive 401. Local CLI writes remain available.

## Tests

```powershell
# Backend (PostgreSQL via TEST_DATABASE_URL, or temporary SQLite fallback)
python -m pytest -q

# Frontend
cd frontend
npm install
npm run test
npm run build
```

## API overview

Public read-only catalog endpoints (unchanged from V1, `/api/v1` prefix):

- `/health`, `/categories`, `/providers`, `/providers/{id}`, `/models`, `/models/{id}`,
  `/offerings`, `/offerings/{id}`.
- Combined search/filter supports q, model/provider name or id, category, capability, modality,
  deployment type, free tier/type, open weight, license, context window, language, price ceilings,
  tool-calling, structured output, availability, sorting and pagination.
- Unknown metadata is `null` — never `0` or `false` unless officially documented.

Authentication (`/api/v1/auth`):

- `POST /register` (unique email, password >= 10 chars, PBKDF2-HMAC-SHA256 hash)
- `POST /login` (returns expiring bearer token)
- `GET /me`, `PATCH /me`, `POST /logout`

Personal workspace (`/api/v1/workspace`, requires bearer token, per-user ownership enforced):

- `/collections`, `/collections/{id}`, `/collections/{id}/items`, `/collections/{id}/items/{offering_id}`
- `/bookmarks`, `/bookmarks/{offering_id}`
- `/notes`, `/notes/{id}`
- `/tags`, `/tags/{id}`, `/offering-tags`, `/offering-tags/{id}`
- `/saved-offerings?q=...`
- `/api-configs`, `/api-configs/{id}` — **non-secret metadata only**; never store real API keys.

Private projects & advisor (`/api/v1/projects`, `/api/v1/advisor`; bearer token required, all
queries scoped to `user.id`, foreign IDs return 404):

- `/projects` GET/POST, `/projects/{id}` GET/PATCH/DELETE, `/archive`, `/restore`
- `/projects/{id}/requirements` (save structured requirements as confirmed profile)
- `/projects/{id}/analyze-text` (analyze a manual description, optionally AI-assisted)
- `/projects/{id}/import` (upload `.md`, `.markdown`, `.txt`; max 512 KB, UTF-8 only)
- `/projects/{id}/evidence`, `/projects/{id}/profiles`, `/profiles/{profile_id}/confirm`
- `/projects/{id}/recommendations` GET/POST, `/recommendations/{recommendation_id}` GET,
  `/recommendations/{recommendation_id}/compare` POST (side-by-side selected offerings)
- `/advisor/cost-estimate` POST (token/retry/infrastructure estimate with explicit uncertainty)

Hard constraints are applied before scoring (`Score = sum(weight × normalized_metric)` with
nonnegative weights summing to 1). Missing measurements remain `null` and are reported through
evidence coverage and uncertainty; they are never fabricated. Each saved recommendation records
its catalog snapshot hash and scoring version. See `docs/adr/0005-deterministic-project-advisor-v3.md`.

Authenticated admin catalog writes (`/api/v1/admin`, `role=admin` required):

- CRUD for `/providers`, `/models`, `/offerings`, plus `/sources` and `/snapshots`.

## Frontend pages

Discovery dashboard, provider directory and detail, model directory and detail (including offering
comparison), offering detail, login, registration, private **Projects** (create/edit/archive/restore/
delete, README/text import, requirement review and clarifications, mode and usage selection,
saved analyses, candidate comparison and exclusion reasons), personal workspace, collections,
bookmarks, private notes and account settings. Authenticated pages redirect to `/login` when no
valid token exists.

## Security notes

See `docs/adr/0004-auth-and-workspace-v2.md` for the authentication strategy,
`docs/adr/0005-deterministic-project-advisor-v3.md` for untrusted-import handling and deterministic
scoring, and `docs/credential-vault-design.md` for the future encrypted credential vault design
(not implemented). No secrets are committed to Git. Imported documents are treated as untrusted
data, never executed, and secrets are redacted before any optional external adapter call.
ModelAtlas never makes automatic paid AI API requests.
