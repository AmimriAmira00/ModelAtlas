# ModelAtlas 8.0.0 release assessment — 2027-01-01

**Decision: suitable for local evaluation with synthetic or approved data. Hold public release.**
The single-host stack and the primary browser journey work locally. Public TLS, hosted CI,
capacity, operational ownership and incident recovery still need evidence. No public deployment,
cloud purchases or paid model runs were performed.

## What changed

| Area | Files and decisions |
|---|---|
| Runtime | `Dockerfile`, `frontend/{Dockerfile,Caddyfile}`, Docker ignore files, `compose*.yaml`, `deploy/`, `tools/configure.py`, `.env.example`. One Python image for migration, API, benchmark worker and scheduler. Caddy serves React. Redis holds expiring counters; PostgreSQL retains durable jobs. |
| Database | `alembic/versions/bf802e98bb21_release_controls.py`, `app/db/models/`, `app/db/session.py`. Add `users.session_version` with zero for existing users, `ix_runs_owner_status` and `ix_jobs_claim`. No planned deletion of application records. |
| Security and operations | `app/main.py`, `app/core/`, `app/auth/`, `app/benchmarks/`, `app/community/routers.py`, `app/projects/`, `app/workspace/routers.py`, `app/catalog/schemas.py`. Account-wide logout, password upgrades, production checks, private revisions, narrower publication fields, provider controls, queue limits, request events and operational metrics. |
| Performance | `app/catalog/services.py`, `app/discovery/{index,search}.py`, `tools/{lab,measure}.py`. SQL pagination for supported filters and batched relationship reads. |
| Browser | `frontend/src/` routing, layout, styles, session handling, API errors, dashboard, alerts, collection sharing and settings. Lazy routes, keyboard skip/focus, mobile navigation, explicit publication selection, onboarding and a copyable feedback form. |
| Verification | `tests/`, `frontend/src/test/`, `frontend/e2e/`, Playwright and Vite configs, `tools/{e2e,recovery}.py`, `.github/workflows/release.yml`, `pyproject.toml`, Python requirements and frontend package manifests. |
| Operations guides | [Installation](../README.md), [development](../CONTRIBUTING.md), [user](user.md), [API](api.md), [architecture](architecture.md), [ADR](adr/0010-operations.md), [deployment](deployment.md), [security](security.md), [recovery](recovery.md), roadmap and changelog. |

## Local verification

| Check | Evidence |
|---|---|
| Python | 114 pytest tests passed in 88.29 s; one Starlette/AnyIO deprecation warning. Compilation passed. |
| Frontend | 16 Vitest tests passed across seven files. TypeScript and Vite production build passed; entry JS 334.79 kB, 98.91 kB gzip. A dependency emitted a nonfatal `use no memo` bundler warning. |
| Browser | One Playwright journey on Windows Edge with Vite, FastAPI, disposable PostgreSQL and a mock worker. Covered registration, logout/login, discovery, saving/bookmarking, project creation, README import, confirmation, recommendations, comparison, benchmark completion, workflow save/JSON download and alert preferences/read state. A second account received 404 for foreign project and export, 403 for admin mutation and an empty inbox. Operator change simulated via API. |
| Static checks | `ruff check app tools` passed for E9/F. Configured `mypy` passed for 20 files. **Full `mypy app` failed: 100 errors in 12 of 76 files.** Includes nullable arithmetic, ORM typing and reused variable types. Broader lint rules also have outstanding findings. CI currently gates the scoped checks only. |
| Dependencies | npm audit reported zero vulnerabilities; pip-audit on development and runtime requirements reported none after moving pytest to development and upgrading it. These are point-in-time package checks. Base images and the host were not security-scanned. |
| Schema | Native application DB upgraded from `91f00e55e4c4` to `bf802e98bb21`. Alembic reported no pending model changes natively and in Compose. Disposable PostgreSQL downgrade to V7 and re-upgrade passed. |
| Restore | Real PostgreSQL 17 custom dump and transactional restore into a second disposable DB: revision `bf802e98bb21`, five offerings, eleven 768-dimensional vectors and zero users. No full private-data restore, failover or recovery-time guarantee. |
| Deployment | Both overlays parsed. Local `atlas8check` migration exited successfully; DB, Redis, worker, scheduler, API and web passed health checks. Caddy validation passed. Seed returned 11 offerings. SPA, deep link, API health, docs and schema returned 200. Discovery returned two results for `structured JSON`. DB and Redis had no host bindings. |
| Protection and metrics | Twelve malformed login submissions returned 422 and the thirteenth 429 through Caddy with real Redis. Health stayed 200. Proxy blocked `/internal/metrics` with 404. Prometheus on loopback reported the target up and `atlas_database_up=1`. Dashboard JSON parsed with four panels; Grafana rendering and notification delivery remain unverified. |

The browser test exposed a session-bootstrap race that reset search input and a delay in
notification checkbox updates. Layout now waits for session resolution; preferences show pending
state and revert on failure. The test waits for login navigation and API readiness.

## Performance evidence

`python -m tools.measure` uses five fixture offerings plus 495 synthetic entries in disposable
PostgreSQL. One warmup was discarded; figures are medians of seven fresh ORM sessions. The
database cache was not flushed. Timings exclude HTTP, browser rendering and queue latency.

| Operation | Rows | Before | After | SQL before → after | Later repeat |
|---|---:|---:|---:|---:|---:|
| Directory, first page ordered by ID | 20 | 143.78 ms | 21.46 ms | 1 → 2 | 15.09 ms |
| Offline discovery, `coding` | 30 | 905.50 ms | 419.43 ms | 514 → 9 | 347.04 ms |

The directory spends an extra statement on total count to avoid materializing all matches.
Discovery still scores many rows. Array filters, large catalogs, high write concurrency, slow
providers, worker throughput and tail latency need representative load tests. No performance
claim is made for the new indexes, authentication or bundle splitting.

## Audit findings and release gates

- A static pass over 76 Python modules found no cycle among directly resolved top-level
  `from` imports. An exact AST comparison found no duplicate function bodies spanning six or
  more lines. Neither check detects all semantic duplication. Large routers, handwritten
  frontend types, legacy array responses and generic dictionary schemas remain maintenance risks.
  Keep existing API contracts compatible while adding explicit response models incrementally.
- See the [security review](security.md) for access controls, untrusted content, browser and
  provider boundaries. Review historical public data separately. A secret detector cannot
  guarantee redaction. There is no user credential vault. Keep external execution disabled
  until quotas, provider permissions, budgets and credential rotation are approved.
- Before public use, resolve full type errors, run hosted CI on the exact revision, lock Python
  dependencies and image digests, scan images, review network trust and least-privilege roles,
  and verify public HTTPS and certificate renewal in authorized staging.
- Test sustained concurrent traffic, loss of Redis/DB, worker interruption and restoration
  with representative private records in isolation. Exercise off-host encrypted recovery,
  alerts and rollback with a named operator. One host has no automatic failover.
- Complete mobile, keyboard, screen-reader and cross-browser acceptance. The browser test uses
  a development frontend; production container checks were HTTP probes. Feedback requires
  manual delivery. GitHub Actions was configured locally and has no hosted run result.
- Set hosting, licensing, retention, moderation, privacy and support policies before registration
  opens. Assign owners for patching, backup verification, costs and incident response.

## Reproduce and maintain

Follow [deployment](deployment.md) for a fresh stack. For the existing verification project use
`docker compose -p atlas8check --env-file .env.compose --profile monitoring ps` and keep the
same project name across restarts. Open `http://127.0.0.1:18080`, follow the [user guide](user.md)
with a synthetic README and mock benchmark, and confirm a second account cannot open the first
account's project. Check the Prometheus target at `http://127.0.0.1:9090/targets`. Stop with
`docker compose -p atlas8check --env-file .env.compose --profile monitoring down` to keep volumes.
Run [development checks](../CONTRIBUTING.md) and a [restore drill](recovery.md) before upgrades.
