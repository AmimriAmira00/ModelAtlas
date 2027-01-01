# ModelAtlas — V8: Deployment and operational hardening

ModelAtlas helps developers discover, organize, compare, evaluate, select and combine AI APIs and
local models according to their project requirements. It is designed for students, independent
developers and engineers with limited budgets, and requires **no paid AI API key** to run.

V8 adds local containers, a TLS deployment configuration, revocable sessions, request limits,
metrics, recovery tools and browser tests. The directory, project advisor and workflow architect
remain available without an LLM. **Release candidate:** check the [release report](docs/release-v8.md)
before exposing any service.

## Local start with Docker

Install Docker Compose v2 and Python 3.12. From the repository root:

```powershell
python -m tools.configure
docker compose --env-file .env.compose up -d --build --wait
docker compose --env-file .env.compose exec api python -m app.cli seed
```

Generate `.env.compose` once and protect it. The stack starts with a separate empty PostgreSQL
volume; it does not import the native database. Open http://localhost:18080 and
http://localhost:18080/docs. Stop with `docker compose --env-file .env.compose down` (keep volumes).
For native V7 upgrades, back up first, install the new dependencies and run `alembic upgrade head`.
Existing users should sign in again. The browser now keeps the bearer token per tab.

- [User guide](docs/user.md) · [API guide](docs/api.md) · [Developer guide](CONTRIBUTING.md)
- [Deployment and monitoring](docs/deployment.md) · [Security and unresolved decisions](docs/security.md)
- [Backup and recovery](docs/recovery.md) · [Architecture](docs/architecture.md)

## Requirements

- Python 3.12
- PostgreSQL 14+ with [pgvector](https://github.com/pgvector/pgvector#installation)
  installed on the database server (tested with PostgreSQL 17.4 and pgvector 0.8.1).
- Node.js 24 LTS and npm (for the frontend)
- pip
- Optional: local [Ollama](https://ollama.com/) for AI-assisted extraction, or a Gemini API key
  with explicit consent for external transmission. Neither is required.

## Installation on Windows (PowerShell)

```powershell
cd C:\Users\amira\OneDrive\Bureau\ModelAtlas
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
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

Install pgvector for the server's PostgreSQL major version. Installing the Python package alone
does not install the server extension. Have the database administrator enable it once per database:

```powershell
psql -U postgres -d modelatlas -c "CREATE EXTENSION IF NOT EXISTS vector;"
psql -U postgres -d modelatlas_test -c "CREATE EXTENSION IF NOT EXISTS vector;"
```

Migrate, seed and start the backend:

```powershell
alembic upgrade head
alembic check
python -m app.cli seed
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --no-access-log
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

### V7 discovery and knowledge operations

On V6 upgrades, keep your existing database and `.env`. Back up the database, install the
extension above, run `python -m pip install -r requirements.txt` and `alembic upgrade head`.
Set `APP_VERSION=8.0.0` if overridden. Start the API and UI as above. In a third terminal,
run `python -m app.benchmarks.worker` for scheduled indexing, refreshes and email delivery.
This also processes previously authorized V5 benchmark jobs. No new benchmark is submitted.

1. Open **Knowledge search** (`/discover`). Try `vectors`, `local models suitable for limited hardware`
   or `models with structured JSON output`. Inspect dated evidence and compare the result with
   the offering detail page. A missing fact stays unknown. An empty result is possible.
2. Enable **Assistant**, ask about coding, then narrow to local deployment. Use **Start over**
   to clear prior text. Sign in to restrict retrieval to a confirmed profile. For hard filters
   use the exact fields; inferred English intent is limited. API usage defaults to 10,000 requests
   with 1,000 input and 500 output tokens each. Tier eligibility does not guarantee free usage.
3. Bookmark an offering and enable **Catalog alerts** (`/alerts`). In an isolated test catalog,
   have an admin change that offering's price using the existing admin API. Refresh the inbox,
   mark the alert read, and compare saved workflow versions. No assignments are rewritten.
4. Administrators open **Community → Moderation dashboard** for source status, pending proposals,
   history and community corrections. Inspect the official source before applying a proposal.
   For unmatched models, uncertain prices, possible removal or free-tier changes, verify and
   edit through the existing catalog admin API/CLI, then choose **Resolved manually**.

**Indexing.** The offline domain vocabulary works immediately. To use learned embeddings,
install `nomic-embed-text:latest` locally in Ollama, run it on loopback port 11434 and set
`DISCOVERY_EMBEDDINGS=ollama` for both processes. Restart and reindex. The adapter requests CPU
inference. If GPU initialization stalls on Windows, launch `ollama serve` with
`$env:CUDA_VISIBLE_DEVICES='-1'` in that terminal. No automatic model
downloads. A worker tick indexes changed public records every `DISCOVERY_INDEX_MINUTES` (60).
An administrator can `POST /api/v1/discovery/index?full=true` with a bearer token in Swagger.
The default `full=false` skips unchanged records. Verification ages at `DISCOVERY_STALE_DAYS` (90).

**Opt-in collection.** `DISCOVERY_REFRESH={}` makes no external collection requests. Only enable
a source after confirming permission and current terms, e.g. `DISCOVERY_REFRESH={"openrouter":1440,"ollama_docs":10080}`.
Values are minutes (minimum 60); restart the worker after changes. The first checks are due
at startup. OpenRouter's public model listing maps only exact `OpenRouter` provider and
model-version IDs. Other IDs enter review. The Ollama documentation index maps to `Ollama`.
Review pending changes before accepting. HTTP failures, redirects, robots restrictions,
invalid content and suspected secrets can block collection. Inspect **Catalog review** for the
last check, next attempt and sanitized error category. Remove a source from configuration to stop it.

**Email.** Configure only through protected environment variables: `DISCOVERY_SMTP_HOST`,
`DISCOVERY_SMTP_USER` (also sender), `DISCOVERY_SMTP_PASSWORD`, and `DISCOVERY_EMAIL_RECIPIENTS`
(JSON array of individually verified account addresses). Require authenticated implicit TLS on
port 465. Verify account ownership independently before allowlisting. Users opt in separately.
Email contains a generic notice; enable in-app alerts for details. Failed sends are marked
failed without automatic resends. Never put credentials in catalog entries or queries.

**API:** under `/api/v1/discovery`, `POST /search` and `/ask` take e.g.
`{"query":"coding","deployment":"local","capabilities":["coding"],"budget":10}`.
Optional `previous` contains up to four earlier questions; `alternative_to` accepts an offering ID.
`profile_id` requires the owner token. `GET /alerts`, `PATCH /alerts/{id}?read=true` and
`PUT /preferences` (`{"in_app":true,"email":false}`) require authentication.
`GET /reviews?history=true`, `POST /reviews/{id}?action=accepted|rejected|resolved` and
`POST /index` require an administrator. See [architecture](docs/architecture.md#discovery-v7).

### V6 workflow architect

For an existing V5 installation, keep your `.env` and data. Run `alembic upgrade head` from
the project root and `npm ci` in `frontend` to install React Flow. Restart the API and frontend
as above. Follow the V7 database prerequisites first.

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
