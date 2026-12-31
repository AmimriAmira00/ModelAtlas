# ADR 0003: Portable Column Types for Migrations

- **Status:** Accepted (V1)
- **Date:** 2026-12-31

## Context

The production database is PostgreSQL, but automated tests should also be runnable locally
without a database server when needed. Native PostgreSQL ENUM types and `CURRENT_TIMESTAMP`
parentheses syntax would break SQLite fallback tests and complicate future migrations.

## Decision

- Use SQLAlchemy `Enum(..., native_enum=False, create_constraint=True, values_callable=...)`
  so controlled vocabularies are stored as VARCHAR with CHECK constraints and lowercase values.
- Use `JSON().with_variant(JSONB(), "postgresql")` for flexible arrays/objects.
- Use `server_default=sa.text("CURRENT_TIMESTAMP")` in Alembic migrations.

## Consequences

- Positive: the same Alembic migration executes cleanly on PostgreSQL 17.4 and SQLite;
  `alembic check` reports no schema drift.
- Negative: checks are enforced by the database rather than a native enum type; application
  validation remains in Pydantic schemas and enums.
