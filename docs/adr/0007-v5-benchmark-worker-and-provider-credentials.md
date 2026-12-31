# ADR 0007: V5 benchmark execution and credentials

- **Status:** Accepted for V5
- **Date:** 2026-12-31

## Context

V5 needs repeatable benchmark runs without making paid APIs mandatory, blocking the API while a
run executes, or introducing unapproved credential storage. The existing credential-vault design
is a proposal only. The application already uses PostgreSQL and `httpx`.

## Decisions

1. Store definitions, immutable run snapshots, jobs and results in PostgreSQL. A separate
   `python -m app.benchmarks.worker` process claims queued jobs with row locks and `SKIP LOCKED`.
   Avoid adding Redis/Celery infrastructure for this version.
2. Read provider secrets only from server environment variables. Do not accept provider keys in API
   payloads, persist them, or expose them in run results.
3. Keep a deterministic mock and local Ollama available without paid provider access. Gemini and
   OpenAI-compatible adapters are optional.
4. Require explicit confirmation to queue every run. Unknown external per-token pricing blocks
   execution. Enforce configured request, token, spend, timeout and concurrency ceilings.
5. Use deterministic metrics. Coding correctness checks are strictly text-based and never execute
   submitted or generated code. Execution failures are distinct from incorrect answers.
6. Share only allowlisted aggregate summaries through V4 community moderation. Do not include
   prompts, test cases, expected outputs, raw generations, project data or credentials.
7. Use benchmark evidence in advisor recommendations only when task, dataset snapshot, prompt and
   evaluator match. Untested candidates remain unknown for these evidence-derived dimensions.

## Consequences

- The worker must be run separately from the API; a queued run will not progress without it.
- Token/cost preflight is an estimate, not a provider invoice guarantee. Per-request caps and
  response token limits constrain exposure; deployments must configure trusted prices before
  external provider use.
- Database-backed queueing avoids an additional service but has less operational tooling than a
  dedicated queue broker.
