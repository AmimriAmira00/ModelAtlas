# ADR 0006: Community publication and moderation (V4)

## Status

Accepted — V4.

## Context

ModelAtlas needs community discoveries, discussion and public collections while preserving the
boundary between user-submitted claims and curated catalog facts. Existing private workspace
collections also contain personal context and must not become public accidentally.

## Decisions

1. **Separate community records from catalog facts.** Contributions reference catalog rows but
   cannot write them. Catalog corrections are proposal submissions. Moderator approval changes only
   the community moderation state; it never changes provider/model/offering prices, free tiers,
   capabilities or restrictions.
2. **Review before public visibility.** Contributions and reviews begin `pending`. Only admins
   (the configured moderator role in this release) can approve, reject or remove them. Owner edits
   return a submission to pending. Initial submission, edits and owner removal each retain a
   numbered immutable revision snapshot; moderation decisions are recorded independently.
3. **Explicit experience/fact labels.** Community submissions are labelled user experience and
   not verified provider facts. A supplied URL means `source_linked`, not independently verified.
   Reviews are subjective by schema and UI. Popularity is displayed as community activity only,
   never as evidence of model quality.
4. **Content safety without publishing credentials.** Inputs are length-validated, stripped of HTML
   tags/control characters and screened for common API key/token/password patterns. HTTP(S) source
   URLs cannot contain embedded credentials. Per-user hourly limits apply to contribution, comment,
   review and report creation; duplicate owner titles and duplicate open reports are rejected.
5. **Public collection allowlist.** A private collection has no public endpoint representation.
   Publishing creates a separate `CollectionPublication` plus selected
   `CollectionPublicationItem` rows, using a separately entered title/description. Only those
   offering IDs and curated catalog display fields are serialized. Private collection description,
   saved discoveries, notes, projects and API configurations are not joined or serialized.
   Unpublishing deletes only the public projection.
6. **Ownership and public access.** Public reads expose approved contributions/reviews and explicit
   published collections. Pending/removed content is visible to its owner and administrators only.
   Private saves are linked to an owned collection and approved contribution. Votes have a database
   uniqueness constraint per contribution/account; a user can change their existing vote direction.
7. **No benchmark execution.** V4 is knowledge sharing and moderation only; benchmark execution,
   automatic testing of submitted code and automatic catalog fact updates remain out of scope.

## Consequences

- New community data is additive and migrated via `2ad0efdd17d2`; V1–V3 schemas and API contracts
  remain intact.
- Current moderation authority uses the existing admin role. A distinct moderator role/permissions
  model can be designed separately if role delegation becomes necessary.
- Source-linked content may still be inaccurate; reports and stale labels remain important, and
  community activity is not a substitute for official-source verification.
- The secret detector covers common credential formats/patterns, not every possible encoding.
  Publication is still moderated, and users are warned not to share credentials.
