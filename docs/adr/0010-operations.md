# ADR 0010: One release image, independent operational roles

Accepted for V8, 2027-01-01.

Run migrations, the API, benchmark execution and scheduled maintenance from the same Python
image. A multi-stage frontend image serves the SPA and terminates TLS with Caddy. PostgreSQL
owns the queue and the public projection. Redis provides shared, expiring request counters.
Losing Redis interrupts protected requests; durable work remains in PostgreSQL.

Keep the existing bearer API and add an account-wide session generation. A logout affects
every device. Browser session storage reduces persistence and remains accessible to page
scripts. Revisit server-side sessions if per-device revocation or stronger browser isolation
becomes a requirement.

One API process per container keeps Prometheus metrics process-local. Use per-instance scraping
when scaling out, size database pools across all processes and retain a single migration owner.
The reference Compose project targets a single host and has no failover guarantee.
