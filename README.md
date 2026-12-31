# ModelAtlas — V2: Personal Workspace and User Interface

ModelAtlas helps developers discover, organize, compare, evaluate, select and combine AI APIs and
local models according to their project requirements. It is designed for students, independent
developers and engineers with limited budgets, and requires **no paid AI API key** to run.

Version 2 adds a React + TypeScript + Vite frontend, user registration/login/logout, admin roles,
private collections, bookmarks, notes, custom tags and a non-secret API configuration library.
All V1 catalog behavior, data and API contracts are preserved.

## Requirements

- Python 3.12+ (3.10+ also supported)
- PostgreSQL 14+ (verified on PostgreSQL 17.4)
- Node.js 20+ and npm (for the frontend)
- pip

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

Authenticated admin catalog writes (`/api/v1/admin`, `role=admin` required):

- CRUD for `/providers`, `/models`, `/offerings`, plus `/sources` and `/snapshots`.

## Frontend pages

Discovery dashboard, provider directory and detail, model directory and detail (including offering
comparison), offering detail, login, registration, personal workspace, collections, bookmarks,
private notes and account settings. Navigation only shows links for implemented pages, and
authenticated pages redirect to `/login` when no valid token exists.

## Security notes

See `docs/adr/0004-auth-and-workspace-v2.md` for the authentication strategy and trade-offs, and
`docs/credential-vault-design.md` for the future encrypted credential vault design (not
implemented). No secrets are committed to Git. The app does not make paid AI API calls.
