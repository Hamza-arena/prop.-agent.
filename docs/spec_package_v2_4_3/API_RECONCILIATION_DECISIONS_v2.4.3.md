# PropAgent AI — API Reconciliation Decisions v2.4.3

## Result

The 14 discrepancy groups from the previous audit are resolved in the proposed specifications. The canonical API inventory contains **110 operations** and is identical by method/path in MASTER_SPEC v2.4.3, proposed SRS v1.0.1 and OpenAPI. The original SRS v1.0 DOCX and faithful Markdown conversion are preserved unchanged in the package. Proposed SRS v1.0.1 remains pending stakeholder approval.

## Decisions implemented

| Change ID | Resolution |
|---|---|
| CR-API-01 | Account recovery uses neutral reset initiation and single-use reset confirmation, with rate-limit/token safety requirements. |
| CR-API-02 | Canonical profile GET/PATCH `/users/me`; `/auth/me` stays identity/session; user preferences remain separate. |
| CR-API-03 | Direct source-listing read by `listing_id`. |
| CR-API-04 | Property compare uses POST with a JSON body containing 2–5 unique property IDs. |
| CR-API-05 | Owner-scoped SSE task events with explicit task lifecycle and reconnect cursor. |
| CR-API-06 | Owner-scoped immutable valuation snapshot read by `valuation_id`. |
| CR-API-07 | Owner findings and Curator assigned-case redacted review are separate endpoints/permissions. |
| CR-API-08 | General report creation is supported outside chat; chat report is an adapter to the same service. |
| CR-API-09 | Curator can trigger only pre-approved scoped ingestion; data-source configuration remains Admin-only. |
| CR-API-10 | Operator/Admin redacted agent-run list. |
| CR-API-11 | Model promote/rollback use immutable `model_version_id`. |
| CR-API-12 | Watchlist detail and default-watchlist property save/unsave aliases added; item CRUD remains canonical. |
| CR-API-13 | Investment scenario read/compare and recommendation route added; memory/feedback mapped to SRS 14.5/18.3. |
| CR-API-14 | Coverage status language separates defined/generated/static-validated from runtime-implemented/tested/approved. |

## Static validation performed

- Master/SRS/OpenAPI method/path inventory: **110 operations**, parity check passed.
- OpenAPI YAML parse and unique operation IDs: passed.
- Static method-level permission and role matrix: passed.
- Requirement traceability: **77 rows** (source FR, AC and NFR entries).

## Important limitations

No FastAPI route handlers were implemented or run. No DB migrations were generated or executed. No live HTTP/authentication, owner/assigned-case enforcement, security penetration, ML, OCR, accessibility or end-to-end acceptance tests were executed. Product, technical, data and security approval is pending. OpenAPI includes typed request schemas for key reconciliation paths but transitional generic request/response schemas elsewhere; these must be replaced or verified against actual Pydantic models before runtime contract tests.
