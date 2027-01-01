# Deployment and maintenance

## Single-host local installation

Use Linux containers, recent Docker Compose v2 and Python 3.12. Check out the source and run
these commands at the repository root. The generator creates **only** `.env.compose` and refuses
to overwrite it. Restrict access with filesystem permissions; on Windows apply a private ACL.
Back it up in a secret manager. Keep the native `.env` separate.

```sh
python -m tools.configure
docker compose --env-file .env.compose config --quiet
docker compose --env-file .env.compose up -d --build --wait
docker compose --env-file .env.compose exec api python -m app.cli seed
docker compose --env-file .env.compose ps
```

The seed command is optional for a new database. Verify imported dates and prices before relying
on them. Check `http://127.0.0.1:18080/api/v1/health`, `/discover`, `/docs` and a mock benchmark.
To create the first operator use `docker compose --env-file .env.compose exec api python -m app.cli user create-admin --email your-address@example.org`
with a real operator address and the interactive password prompt. Never pass passwords on the command line.

`docker compose --env-file .env.compose down` stops containers and preserves volumes. Keep the
same project name and directory across upgrades. Changing either can select a new volume.
For local API reload add `-f compose.yaml -f compose.dev.yaml` before `up`. Restart workers after
editing Python. Rebuild web after changing frontend files or use the native Vite workflow in README.

## Service boundaries and configuration

- Caddy serves the Vite build and proxies API requests, with an 8 MiB request cap. Only loopback
  port 18080 is published by default. Forwarded headers are trusted inside this network. Keep
  the API and worker networks private to this deployment. Never publish API port 8000 directly.
- PostgreSQL 17 + pgvector stores durable records. `deploy/init.sh` initializes a non-superuser
  application role **on a new volume only**. Alembic runs once before other application roles.
  The app role can perform DDL. Separate migrator and runtime permissions before multi-tenant hosting.
  Do not attach an unrelated existing cluster to this initialization script.
- Redis authenticates and persists rate counters. PostgreSQL and Redis have no published ports.
  Keep internal traffic on a trusted host. Redis loss can reset counters; downtime returns 503.
- Benchmark and scheduler roles share the API image. The reference setup queues mock runs only.
  The scheduler indexes periodically; remote collection and email are off by default. See V7
  instructions for approved `DISCOVERY_REFRESH` and `DISCOVERY_SMTP_*` settings. Do not place
  paid keys in images, user records, CI or shared public deployments.
- `.env.compose` holds four independent hex secrets. Do not print expanded Compose configuration
  or share `docker inspect`. Editing the DB passwords alone cannot change roles on existing volumes.
  Rotate in the database first under maintenance, then synchronize configuration and restart.
  Rotate `ATLAS_SIGNING_KEY` to invalidate all sessions. Session lifetime defaults to 60 minutes.
- All long-running services restart unless stopped. Docker health failures alone do not restart
  a process. Readiness checks DB schema, vector and Redis. Worker heartbeats check loop progress,
  not completion of individual jobs. Inspect stalled jobs and health before restarting. Do not
  replay uncertain provider calls. Default benchmark concurrency is two. Each Python process can
  open up to ten DB connections; budget for all replicas, migrations, admin and backups.

## HTTPS deployment plan — requires explicit authorization

The deployment overlay adds a Caddy HTTPS site and a TCP 443 mapping. For an approved host
configure `ATLAS_DOMAIN` with its DNS hostname, `ATLAS_ORIGIN=https://<hostname>`,
`ATLAS_HTTP_PORT=80`, and `ATLAS_BIND` with the intended interface address. Bind stays loopback
unless changed. DNS, firewall, certificate issuance and renewal must work for that host.
Restrict ingress to 80/443, protect management access separately and retain the certificates
volume. Validate with `docker compose --env-file .env.compose -f compose.yaml -f compose.deploy.yaml config --quiet`.
After authorization use the same files with `up -d --build --wait`. Check redirects, certificate
chain, hostile origins, client IP handling behind any additional load balancer, and renewal.
No external service or DNS provisioning is included.

Managed hosting can replace the local PostgreSQL and Redis services with private, TLS-enabled
equivalents. Require pgvector, verified server certificates, backups, regional controls and
a secret manager. Adapt the connection URLs, health dependencies and network policies first.
For larger installations use immutable image digests, a migration job per release, separate
API and worker scaling, egress allowlists and load tests. Confirm costs before provisioning.

## Monitoring and operations

Run `docker compose --env-file .env.compose --profile monitoring up -d prometheus` after starting
the stack. The Prometheus console binds to `127.0.0.1:9090`; restrict it to the operator.
Use a trusted Grafana instance with this Prometheus as its default data source and import
`deploy/dashboard.json`. Verify actual network reachability from Grafana. `/internal/metrics`
is unauthenticated on the private API network and blocked at Caddy. Never publish it directly.

Request JSON includes generated request ID, route template, HTTP method, status, duration and
exception class. Correlate an error with the `X-Request-ID` response. No query or payload is
needed. Restrict log access, set host rotation and alert on:

- `up{job="modelatlas"} == 0`, `atlas_database_up == 0` or unhealthy worker containers.
- Rising `rate(atlas_errors_total[5m])`, sustained 5xx or latency above your measured objective.
- Growing `atlas_benchmark_jobs{status="queued"}`, increasing `atlas_failed_samples` or
  `atlas_refresh_errors > 0`. Check worker resources, provider configuration and review queue.

Metrics are per process. Job and failure gauges reflect persisted rows; do not sum them across
API replicas. Review disk, pool saturation, source freshness, failed mail and backups daily.
Recheck dependencies and images regularly, exercise recovery after schema changes, and document
your actual service objectives and on-call owner. See [recovery](recovery.md).
