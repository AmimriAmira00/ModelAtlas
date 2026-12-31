# ADR 0008: Design-time workflow planning and immutable reports

Accepted for V6 · 2027-01-01

## Context

The advisor must explain when extra specialization earns its integration cost. A workflow
can mix AI, manual decisions and conventional software. The catalog often lacks prices or
measurements. A saved decision must remain inspectable after the evidence changes.

## Decision

Use deterministic templates and the same strict DAG language for manual editing. React Flow
provides visual editing; the API validates the complete graph again on preview and save.
Use the standard library for topological sorting and bounded route enumeration. Represent
optimization as a single revision, a fallback as one compatible second offering and workers
as independent responsibilities. Conditions are inert labels.

Apply V3 scoring to eligible offerings, optionally using private V5 evidence. Prefer fewer
integrations when benefits are small. Keep operational measurements and decision scores
distinct. The comparison is a bounded search and cannot prove a global optimum.

Save the validated graph, assumptions, assignments, catalog fingerprint and comparison in
one transaction. Composite keys keep edges within a version. Historical offering identifiers
and display names live in the assignment snapshot so changes to the catalog cannot silently
rewrite reports. Serialize only design fields; reject credential-like content and sanitize
diagram labels. Reports remain private to the owner.

## Consequences

Planning works without a model, credentials or a running worker. No workflow can start a job,
call a provider, invoke a tool or execute a condition. Snapshot duplication costs storage but
avoids recalculating historical results. Users must validate inferred responsibilities, benchmark
representativeness, hardware capacity and operating assumptions before implementation.
