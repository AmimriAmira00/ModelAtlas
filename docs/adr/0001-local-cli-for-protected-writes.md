# ADR 0001: Local CLI for Protected Catalog Writes in V1

- **Status:** Accepted (V1)
- **Date:** 2026-12-31

## Context

V1 requires that catalog creation, modification and deletion happen only through a protected
administrative mechanism or local management commands, with no unrestricted public write
endpoints before authentication exists.

## Decision

Implement all writes in a shared service layer (`app/catalog/services.py`) invoked by a local
Typer CLI (`python -m app.cli`). Expose only GET endpoints in `app/main.py` and
`app/catalog/routers.py`; enforce this in tests by inspecting OpenAPI and asserting 405 on
write methods.

## Consequences

- Positive: no unauthenticated HTTP writes are possible; all write logic is reusable once
  authenticated admin endpoints are introduced in V2; CRUD can be tested directly against
  the service layer.
- Negative: catalog editing requires local terminal access to the machine/database during V1.
