# Development and contributions

Use Python 3.12, PostgreSQL 17 with pgvector and Node 24. Follow the native [installation
guide](README.md) with `requirements-dev.txt`. Create distinct **disposable** test and
development databases. Test fixtures clear the configured test database. Never use a live
database or run simultaneous pytest processes against the same test database.

```sh
python -m pip install -r requirements-dev.txt
alembic upgrade head
alembic check
ruff check app tools
mypy
python -m pytest -q
python -m pip_audit -r requirements-dev.txt
cd frontend
npm ci --ignore-scripts
npm test
npm run build
npm audit --audit-level=moderate
npx playwright install chromium
cd ..
python -m tools.e2e
python -m tools.measure
python -m tools.recovery drill
```

The last three commands need a local disposable PostgreSQL role with CREATEDB and permission
to install vector. Use an isolated development cluster. The browser test starts the API,
benchmark worker and Vite on loopback, uses Edge when installed on Windows or Playwright
Chromium, and submits a mock job. Ports 18722 and 18723 must be free. The recovery drill also
requires matching PostgreSQL clients on PATH. On interruption check for abandoned `atlas_lab_`
databases and verify ownership before removing anything.

`pyproject.toml` gates backend fatal/undefined/unused-code lint and mypy on core, auth, main
and operational tools. Full `mypy app` still has legacy typing debt. Frontend builds run strict
TypeScript. GitHub Actions runs on pushes and pull requests with synthetic data.

Keep changes focused. Separate validation, authorization, queries and UI. Include migration
and rollback notes, tests for foreign owners and error paths, documentation, performance evidence
for optimizations and a changelog entry. Never commit secrets, private datasets, database
archives, browser traces or `.env` files. Report suspected security issues privately to the
maintainer. Licensing and external contribution terms need owner approval before distribution.
