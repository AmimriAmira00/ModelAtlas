# ADR 0004: V2 Authentication and Personal Workspace

- Status: Accepted (V2)
- Date: 2026-12-31

## Context
V2 requires user accounts, protected personal workspace data, and a responsive frontend while preserving V1 catalog behavior and avoiding unnecessary dependencies.

## Decision
- Use email+password accounts stored in PostgreSQL with **PBKDF2-HMAC-SHA256** password hashes (stdlib). Passwords are never stored or logged.
- Use **stateless signed bearer access tokens** (HMAC-SHA256, expiring; `SECRET_KEY` from env) for API authentication. The frontend stores the token in `localStorage` and sends `Authorization: Bearer`.
- Keep the public catalog read-only. Add `/api/v1/auth/*` and `/api/v1/workspace/*` endpoints; workspace endpoints require authentication and enforce per-user ownership in service/router queries.
- Keep catalog administrative writes local-only via CLI (`python -m app.cli`) in V2; no public catalog write endpoints.
- Implement a React+TypeScript+Vite frontend that calls the existing API; no hardcoded catalog mock data.

## Security trade-offs
- **PBKDF2 vs Argon2id/bcrypt**: PBKDF2 is available in stdlib and avoids a dependency/C build risk on Windows; Argon2id would be stronger against GPU attacks. Hash format is versioned for future migration/rehash-on-login.
- **Stateless tokens vs server sessions**: stateless tokens are simple and scale locally, but cannot be instantly revoked before expiry. Logout is client-side token discard plus a symmetric API endpoint. A server-side session/refresh-token table can be added later for revocation and rotation.
- **localStorage token storage**: simple for SPA/dev; vulnerable to XSS. The app avoids rendering untrusted HTML and keeps CORS restricted. HttpOnly secure cookies would be preferable with CSRF protection in a hardened deployment.
- **No email verification/password reset in V2**: reduces scope; can be added before production.

## Consequences
- V1 catalog endpoints and data remain intact.
- User workspace data is isolated by `user_id` foreign keys and ownership checks.
- Real API keys are not stored; only non-secret config metadata is stored, with a reviewed design doc for a future vault.
