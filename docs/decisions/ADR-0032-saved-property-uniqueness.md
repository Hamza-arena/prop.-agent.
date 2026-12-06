# ADR-0032: Enforce uniqueness for saved properties and watchlist membership

- **Status:** Accepted for implementation under the user's full-authority instruction.
- **Context:** The source schema defines one saved-property membership per `(user_id, property_id, watchlist_id)`. The existing `saved_properties` table has no such uniqueness constraint and allows duplicate user/property rows. Adding `watchlist_id` makes those legacy rows collide under the canonical no-watchlist membership rule.

## Options considered

1. Leave duplicates unconstrained until a future cleanup. This preserves current writes but does not satisfy canonical database integrity.
2. Preflight existing rows and fail the migration with duplicate IDs/counts if any collide; after a clean preflight, add separate partial unique indexes for rows outside a watchlist and rows inside a watchlist. **Recommended and selected** because it enforces the canonical rule without deleting or merging existing data.
3. Automatically retain one row and delete duplicates during upgrade. This is unsafe because duplicate notes and timestamps may carry user meaning.

## Decision and consequences

- Before any DDL in the revision, detect duplicate `(user_id, property_id)` pairs in the legacy table and stop with an actionable error if found.
- Add unique partial indexes for `(user_id, property_id)` when `watchlist_id IS NULL` and `(user_id, property_id, watchlist_id)` when it is non-null.
- Add characterization coverage for the old schema's permissive behavior and migration coverage proving the preflight leaves duplicate rows intact.
- This deliberately narrows future duplicate-save writes to match the v2.4.3 data-integrity requirement. It does not merge existing rows; a database containing duplicates needs a separately reviewed data-resolution decision before upgrade.
