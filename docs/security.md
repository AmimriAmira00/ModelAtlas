# Security review and outstanding decisions

This is a defensive source review with automated checks, not a certification or independent
penetration test. Assume all requests, uploads, source text, outputs and community posts are untrusted.

| Area | Controls and remaining risks |
|---|---|
| Authentication | Random salts, PBKDF2-SHA256 with 600,000 iterations for new passwords, existing hashes upgraded on login, signed expiring bearer tokens, active role from DB and account-wide invalidation. Restrict registration externally until account verification, recovery and MFA policies exist. Account creation can reveal existing emails. |
| Sessions / CSRF | Tokens are sent in Authorization headers, never auth cookies. Browser storage is tab-scoped and readable by injected scripts. Explicit origins and no credentialed CORS. Logout needs a successful API request to revoke server-side access. If moving to cookies, add CSRF defenses and secure cookie attributes first. |
| Authorization | Owned resources use account-scoped queries and foreign-ID checks. Revision history is owner/admin only. Public collections use explicit selections and separate descriptions. Benchmark sharing uses aggregate fields and catalog IDs, excluding private aliases, configuration hashes, prompts and samples. Check all new nested endpoints with two accounts. |
| SQL and XSS | ORM predicates, bound parameters and allowlisted sort columns. React renders strings as text. Public inputs have credential checks, links have scheme restrictions, and Caddy applies a SPA CSP, no framing and no sniffing. Inline styles are allowed. API docs use third-party assets; restrict interactive docs at a public edge. Review existing historical links and previously published content before migration to a public host. |
| Uploads and prompt injection | Proxy caps bodies at 8 MiB, native middleware checks declared length, README imports are bounded UTF-8 text/Markdown (512 KiB default). Never execute uploads. Public retrieval rechecks status and fingerprints and excludes private project evidence. Template answers cannot call tools. AI-assisted extraction is optional and output can be wrong. Treat copied examples and exported diagrams as untrusted. |
| SSRF / credentials | Fixed collector origins, public IP checks, pinned TLS, no redirects, bounded response reads and robots checks for docs. Provider endpoints are operator-controlled. Keep trusted hosts and outbound firewall rules. The settings library accepts configuration metadata only. No credential vault exists. Environment secrets can be visible to host administrators. Heuristic redaction cannot identify every secret or personal detail. |
| Abuse | With Redis enabled: per peer 12 login/register requests, 60 discovery/write requests and 240 general requests per separate 60-second window. NAT users share limits. The proxy is trusted to replace forwarded addresses. Use edge protection and quotas for distributed traffic. Benchmark queue admission locks the owner and defaults to three active runs; production non-mock runs require specific operator allowlisting. Limits and cost estimates are not billing guarantees. |
| Logging and dependencies | Request IDs and route templates avoid logging private bodies. Disable raw access logs and debug mode. Check platform logs and exception exporters before enabling them. CI audits Python and npm dependencies. Pin and scan release images and generate reviewed Python locks before public deployment. |

## Incident procedure

Restrict ingress, stop external workers, isolate affected credentials and rotate signing or
provider keys as appropriate. Record time and request IDs without copying sensitive material.
Review audit events, recipients, affected owners and backups. Remove harmful public contributions
through moderation and rebuild the public index. Restore only trusted archives. Contact the
responsible operator privately; define notification obligations before accepting outside users.

## Decisions for the owner

- Hosting, data residency, availability objectives, recovery time and acceptable data loss.
- Application licensing, third-party model redistribution, collector terms and source permissions.
- Retention and erasure for project imports, benchmark outputs, moderation history, logs, backups and mail.
- Credential manager and rotation ownership. `credential-vault-design.md` remains a proposal.
- Moderation coverage, appeals, copyright reporting, abuse handling, support and incident contact.
- User verification, feedback destination, privacy notice, accessibility acceptance and operating budget.
