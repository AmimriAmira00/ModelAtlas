# ModelAtlas — V1: AI API & Model Directory

ModelAtlas helps developers discover, organize, compare, evaluate, select and combine AI APIs and
local models according to their project requirements. It is designed for students, independent
developers and engineers with limited budgets, and requires **no paid AI API key** to run.

Version 1 delivers a relational catalog backend with provenance, search, filtering and Swagger
documentation. There is no frontend application yet (planned for a later version).

## Requirements

- Python 3.12+ (3.10+ also supported)
- PostgreSQL 14+ (V1 has been verified on PostgreSQL 17.4)
- pip

## Installation on Windows (PowerShell)

```powershell
cd C:\Users\amira\OneDrive\Bureau\ModelAtlas
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set `DATABASE_URL` to your local PostgreSQL database:

```dotenv
DATABASE_URL=postgresql+psycopg://modelatlas:modelatlas@localhost:5432/modelatlas
TEST_DATABASE_URL=postgresql+psycopg://modelatlas:modelatlas@localhost:5432/modelatlas_test
```

Create the role and databases once with `psql`:

```powershell
psql -U postgres -c "CREATE ROLE modelatlas LOGIN PASSWORD 'modelatlas';"
psql -U postgres -c "CREATE DATABASE modelatlas OWNER modelatlas;"
psql -U postgres -c "CREATE DATABASE modelatlas_test OWNER modelatlas;"
```

## Database migrations

```powershell
alembic upgrade head
alembic check
```

## Seed the catalog

```powershell
python -m app.cli seed
```

The seed is idempotent: it records official-source-backed providers, models, offerings, 12 AI
categories and provenance snapshots. Unknown values are left `NULL` rather than filled with `0`
or `false`. Re-running the command does not overwrite edits or delete user data.

## Run the API

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc
- OpenAPI schema: http://127.0.0.1:8000/openapi.json
- Health: http://127.0.0.1:8000/api/v1/health

## Public read endpoints (`/api/v1`)

| Endpoint | Description |
| --- | --- |
| `GET /api/v1/health` | API and database connectivity check |
| `GET /api/v1/categories` | The 12 AI category definitions |
| `GET /api/v1/providers` | Search/filter providers; `GET /api/v1/providers/{id}` for detail + snapshots |
| `GET /api/v1/models` | Search/filter models; `GET /api/v1/models/{id}` for detail + snapshots |
| `GET /api/v1/offerings` | Search/filter provider-model offerings; `GET /api/v1/offerings/{id}` for detail + snapshots |

All list endpoints support `page` (≥1), `page_size` (1–100), `sort_by` and `sort_order`
(`asc`/`desc`) and return `{items, total, page, page_size, pages}`. Errors use a consistent
`{"error": {"code", "message", "details"}}` envelope.

Example combined search:

```text
GET /api/v1/offerings?category=coding,reasoning&deployment_type=cloud&free_tier=true&open_weight=true&context_window_min=64000&max_input_price=1.00&tool_calling=true&sort_by=input_price&sort_order=asc
```

Free API tiers, temporary trials, free credits and local execution are distinct
`free_tier_type` values; `free_tier=true` refers to a free API tier and can be combined with
`free_tier_type` to distinguish them precisely.

## Administrative writes (local CLI only)

V1 exposes **no public write endpoints**. Catalog changes are performed locally through Typer
commands, which keeps unauthenticated writes impossible before authentication exists:

```powershell
python -m app.cli provider create --name "Example Cloud" --authentication-type api_key
python -m app.cli model create --name "Example Tiny" --developer "Example Labs" --categories large_language_models --open-weight
python -m app.cli offering create --provider-id 1 --model-id 1 --deployment-type cloud --input-price 0.10 --output-price 0.20 --pricing-unit per_1M_tokens --currency USD
python -m app.cli provenance source-create --name "Official Docs" --url "https://example.com/docs" --source-type official_docs
python -m app.cli provenance snapshot-create --entity-type offering --entity-id 1 --source-id 1 --verification-status verified --payload '{"context_window": 8192}'
python -m app.cli provider delete 1 --yes
```

Run `python -m app.cli --help` and `<command> --help` for all options.

## Tests

```powershell
# Against PostgreSQL when TEST_DATABASE_URL is configured in .env;
# otherwise an isolated temporary SQLite database is used.
python -m pytest -q
```

The test suite covers relationships, migrations (upgrade/downgrade/check), local CRUD,
search and combined filters, pagination, sorting, invalid requests, unknown metadata,
seeded provenance, and public write protection.

## Project layout

```text
app/
  core/       config, enums, slug helpers, error envelopes, pagination
  db/         SQLAlchemy models, base types, engine/session
  catalog/    Pydantic schemas, repositories, services, public routers, seed system
  cli.py      local management CLI (protected writes)
  main.py     FastAPI app and health endpoint
alembic/      versioned migrations
tests/        pytest suite and synthetic fixtures
docs/         architecture, roadmap, ADRs
```

See [docs/architecture.md](docs/architecture.md), [docs/roadmap.md](docs/roadmap.md),
[docs/adr/](docs/adr/), [CHANGELOG.md](CHANGELOG.md) and [AGENTS.md](AGENTS.md).

## Known V1 limitations

- No authentication, user accounts, dashboards or frontend UI yet.
- Search uses substring matching in SQL plus in-memory JSON-array matching; suitable for the
  initial catalog scale, but full-text ranking/indexing is deferred.
- Seed data reflects official documentation observed on 2026-12-31; provider prices and model
  availability can change, so provenance snapshots should be refreshed regularly.
