# API guide

The running version supplies the route and schema reference at `/docs`, `/redoc` and
`/openapi.json`. Prefix application routes with `/api/v1`. Use same-origin requests in the SPA.
Example for the local Compose stack:

```powershell
$base = 'http://localhost:18080/api/v1'
Invoke-RestMethod "$base/health"
Invoke-RestMethod "$base/offerings?page=1&page_size=20"
Invoke-RestMethod "$base/discovery/search" -Method Post -ContentType application/json -Body '{"query":"coding","deployment":"local"}'
```

`POST /auth/register` and `/auth/login` accept email and password. Send the returned access
token as `Authorization: Bearer <token>` over TLS. Never include it in a URL. `GET /auth/me`
checks identity; `POST /auth/logout` invalidates all current sessions. No browser auth cookies.

| Area | Access and behavior |
|---|---|
| `/providers`, `/models`, `/offerings`, `/categories` | Public GET; list endpoints use `page`, `page_size` (up to 100 where paginated), `items`, `total`, `pages`. |
| `/workspace`, `/projects` | Owner access. Import via multipart `/projects/{id}/import`; confirm a profile before recommending. |
| `/community` | Approved public views; authenticated writes and restricted revisions. |
| `/benchmarks` | Owner definitions, estimates, explicit asynchronous runs (202), status, cancellation and sanitized publication. |
| `/workflows` | Owner previews and saved versions. `GET /workflows/{id}/versions/{number}/export?format=json` returns `content`. |
| `/discovery` | Read-only search/ask POST; profile and inbox access require ownership. Index and review actions require admin. |
| `/admin` | Administrator catalog and moderation writes. |

Most failures use `{"error":{"code":"…","message":"…","details":[]}}`. Inspect `X-Request-ID`;
422 indicates validation, 401 expired/missing auth, 403 insufficient privilege, 404 absent or
foreign resource, 409 state conflict, 413 oversized request, 429 throttling and 503 unavailable
dependency. Proxy errors can be plain text. Respect `Retry-After`. Do not blindly retry writes
or paid runs. V1 list envelopes and older workspace arrays differ; consult the schema and client
types. Some response schemas remain generic dictionaries.
