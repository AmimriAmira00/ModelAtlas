# ModelAtlas — V6: Intelligent Workflow Architect

ModelAtlas helps developers discover, organize, compare, evaluate, select and combine AI APIs and
local models according to their project requirements. It is designed for students, independent
developers and engineers with limited budgets, and requires **no paid AI API key** to run.

Version 6 adds a private workflow editor and architecture recommendations. It builds on the
catalog, workspace, project advisor, community and opt-in benchmark laboratory. Planning runs
locally in the API with no provider calls, workflow execution or benchmark worker requirement.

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
BENCHMARKS_ENABLED=true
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

### V6 workflow architect

For an existing V5 installation, keep your `.env` and data. Run `alembic upgrade head` from
the project root and `npm ci` in `frontend` to install React Flow. Restart the API and frontend
as above. If you explicitly set `APP_VERSION`, update it to `6.0.0`.

1. Sign in and open **Workflow architect** (`/workflows`). Select a confirmed project profile
   or enter **Transcribe audio, summarize the transcript, then request human approval**.
2. Choose **Generate plan**. Review contracts and eligibility. Compare with **Summarize notes**
   in a new workflow. A single model can cover several steps; a specialized design needs
   distinct primary models. Unsupported families stay unavailable.
3. Select a step to pin an offering, set a one-time fallback, enter a measured time assumption,
   or specify private V5 run IDs. Drag handles to connect nodes or use **+ Dependency**.
   Add a back edge and select **Recalculate** to check cycle rejection. Disconnect it to continue.
4. Enter monthly traffic, token counts and infrastructure cost under **Usage and cost assumptions**.
   Recalculate the edited graph. **Regenerate from pattern** replaces the diagram. Verify the
   inferred constraints and use a confirmed profile for precise requirements.
5. Select a feasible comparison row and **Save version**. Make a change, recalculate and save
   again. Reopen version 1 under **Saved versions** and download Markdown, JSON or Mermaid.
   Reports include private design text. Review before sharing and never enter credentials.

The [architecture notes](docs/architecture.md#workflow-architect-v6) describe the ranking,
estimation conventions and limits. The advisor provides design guidance only.

### V5 benchmark worker

Start the API as above, then in another PowerShell window start the durable queue worker:

```powershell
python -m app.benchmarks.worker
```

Open **Benchmarks** in the authenticated UI. Save a definition, inspect its estimate, then explicitly
confirm the request count and maximum budget before queuing. The deterministic `mock` provider can
be used without any external service. Ollama is local. For Gemini or an OpenAI-compatible endpoint,
set credentials and trusted per-million input/output prices only in the server `.env`; do not put
keys in benchmark JSON or browser settings. Unknown pricing blocks execution. Coding checks are
text-only; source is never executed. The worker must be running for queued work to progress.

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

Private workflow API (`/api/v1/workflows`, bearer token required):

- `GET /api/v1/workflows` lists owned workflow IDs and latest version numbers, confirmed
  profiles and available catalog references. `POST /plan` previews a design without saving.
- `POST /api/v1/workflows` creates version 1. `POST /{id}/versions` appends a validated version.
  Both accept the same draft as preview. Supply `objective` or `profile_id`, optional `template`,
  `usage`, `architecture`, and optionally manual `nodes` and `edges`. Example:

  ```json
  {
    "name": "Review queue",
    "objective": "Classify requests and escalate uncertain answers",
    "nodes": [
      {"key": "classify", "name": "Classify", "capability": "text_classification"},
      {"key": "review", "name": "Review", "kind": "human", "capability": "approval"}
    ],
    "edges": [{"source": "classify", "target": "review", "condition": "Uncertain", "probability": 0.15}]
  }
  ```

- `GET /{id}/versions/{number}` returns a frozen report. Append `/export?format=json`,
  `/export?format=markdown` or `/export?format=mermaid`. Text exports return `{content: ...}`.
  There are no workflow execution endpoints.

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

Community (`/api/v1/community`; public discovery reads, authenticated submissions/interactions):

- `GET /community/contributions` supports text, provider/model, capability, category, deployment,
  tag, publication date, popularity and verification-status filters. Popularity is explicitly not
  a model-quality signal.
- `POST /community/contributions`, `GET /community/mine`, owner `PATCH`/`DELETE`, and revision
  history. New or edited content is pending moderation; owners retain revision history.
- Contribution votes (one row per account; up/down can be changed), comments, reports including
  stale-information reports, subjective provider/model/offering reviews and helpful-review marks.
- `POST /workspace/collections/{id}/discoveries/{contribution_id}` saves an approved discovery to
  an existing **private** collection.
- `POST /workspace/collections/{id}/publish` publishes an explicit snapshot of selected offerings
  with a separate public title/description. Collections are private by default;
  `DELETE /workspace/collections/{id}/publish` unpublishes them. Public DTOs contain only the
  explicitly selected catalog offerings and public metadata—never private notes, projects, configs
  or credentials.
- Admin-only `/admin/community/moderation`, contribution/review/report decision routes and
  `/admin/community/actions` history. Catalog correction submissions are proposals only and never
  mutate catalog records automatically.

Published text is length-limited, stripped of HTML tags/control characters, scanned for common
credential patterns, and rate-limited. External URLs must use HTTP(S) and cannot embed credentials.
Submitted experiences are labelled as community claims; source-linked means a link was supplied,
not that the claim has been independently verified. Administrators are the configured moderators
in this release.

## Frontend pages

Discovery dashboard, provider directory and detail, model directory and detail (including offering
comparison), offering detail, login, registration, private **Projects** (create/edit/archive/restore/
delete, README/text import, requirement review and clarifications, mode and usage selection,
saved analyses, candidate comparison and exclusion reasons), personal workspace, collections,
bookmarks, private notes and account settings. Authenticated pages redirect to `/login` when no
valid token exists. V4 adds **Community** search/submission/reviews/comments/reporting, an
administrator moderation dashboard, and explicit publish/unpublish controls in Collections.
V5 adds the authenticated **Benchmarks** workspace with estimates, confirmed asynchronous runs,
progress/cancellation, separate metric views and sanitized community publishing.

## Security notes

See `docs/adr/0004-auth-and-workspace-v2.md` for the authentication strategy,
`docs/adr/0005-deterministic-project-advisor-v3.md` for untrusted-import handling and deterministic
scoring, `docs/adr/0006-community-publication-and-moderation-v4.md` for community/publication
boundaries, and `docs/adr/0007-v5-benchmark-worker-and-provider-credentials.md` for benchmark
execution. Provider keys remain server-environment-only; `docs/credential-vault-design.md` is a
future encrypted credential vault design
(not implemented). No secrets are committed to Git. Imported documents are treated as untrusted
data, never executed, and secrets are redacted before any optional external adapter call.
ModelAtlas never makes automatic paid AI API requests.
