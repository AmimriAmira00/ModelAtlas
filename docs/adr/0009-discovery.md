# ADR 0009: Local retrieval and human-reviewed catalog refresh

Accepted for V7 · 2027-01-01

## Decision

Use pgvector exact cosine distance and a small versioned offline concept encoder, with an
optional locally installed Nomic encoder identified by its Ollama digest. Keep the public
projection explicit. Recheck visibility and document fingerprints at read time. Combine
retrieved records with deterministic text generation and retain follow-ups only in the browser.
The assistant cannot execute model instructions, tools, HTML or downloaded code.

Use the V5 worker process with independent maintenance capacity. Keep scheduled source jobs
separate from benchmark jobs because benchmark runs require a user, model and spending consent.
Capture typed source proposals, require explicit review and publish accepted values and alerts
atomically. External source identifiers cannot select a URL. Notifications are opt-in.

## Consequences

No paid service or hosted model is needed. Domain synonyms cover a limited vocabulary;
learned embeddings require a local service. Exact scans and rebuilding public projections on
each request favor correctness for a small catalog and will require profiling at scale.
Unknown measurements and ambiguous source changes can require manual investigation. Adding
a source requires a reviewed adapter and tests. Downgrading removes V7 history and maps new
enum states to unknown/unverified; back up first. The shared vector extension is retained.
