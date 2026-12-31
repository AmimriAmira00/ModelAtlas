# Credential Vault Design (V2 design only — not implemented)

## Goal
Allow users to store real provider API keys/secrets securely in a future version. V2 intentionally stores **only non-secret configuration metadata** (provider/model/endpoint/docs URL/env var name/notes) and must never store actual credentials.

## Threat model / constraints
- Secrets must never appear in logs, error messages, API responses, analytics, exports, or git.
- A database leak alone must not reveal usable plaintext keys.
- Access must be strictly per-user; admins must not read user secrets by default.
- Imported docs/prompts are untrusted; secrets must never be interpolated into prompts.

## Proposed design (for review before implementation)
- **Storage model**: `credentials` table with `user_id`, `provider_name`, `label`, `ciphertext`, `nonce`, `key_version`, `created_at`, `last_used_at`, `revoked_at`. No plaintext column.
- **Encryption**: envelope encryption. A master key (KEK) from environment/KMS encrypts per-record data encryption keys (DEKs), or use a KMS-managed AEAD key directly. Use authenticated encryption (AES-256-GCM or XChaCha20-Poly1305). Include AAD = user_id + credential_id + purpose.
- **Key management**: master key outside DB (env for local dev only; KMS/HSM/Vault in production). Support key rotation via `key_version` and background rewrap/re-encrypt. Never commit keys.
- **API behavior**: write-only secret field on create/rotate; responses return masked metadata only (e.g. `sk-...abcd`). No endpoint returns plaintext after creation. Optional one-time reveal is discouraged; prefer rotate.
- **Authorization**: owner-only access enforced in service layer; constant-time ownership checks; audit log records metadata events (created/rotated/revoked/used) without secret values.
- **Deletion**: hard-delete ciphertext + DEK; revoke tokens/jobs using the credential; ensure backups/replicas follow retention policy.
- **Runtime use**: secrets injected server-side just-in-time for approved provider adapters; never sent to frontend. Paid API calls require explicit user action and clear cost/risk confirmation.
- **Validation**: length/format checks per provider; reject obvious non-secrets/placeholders; rate-limit create/rotate/test endpoints.
- **Migration plan**: implement only after security review, add migration + tests for masking/authz/audit/no-log guarantees.

## V2 implementation status
Implemented now: non-secret `api_configurations` records (env var name + notes). Not implemented: secret storage, encryption, KMS integration, secret reveal/test-call flows.
