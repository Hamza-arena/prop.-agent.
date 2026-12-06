# ADR-0034: Data Source Authorization, Timestamp Semantics, and Reliability Scoring

- **Status:** Accepted (Phase 2)
- **Context:** `MASTER_SPEC.md` Section 5 and Section 19 (Phase 2 gate) require 100% source authorization before ingestion, explicit timestamp semantics, and live source reliability scoring.

## Decision

1. **Source Authorization Gate (100%):** Every `DataSource` must record `license_reference`, `permitted_use`, `refresh_policy`, and `terms_acknowledged=True`. Both `ingest_listings()` and `POST /api/v1/admin/ingestion/jobs` reject any disabled or unacknowledged source (`422 Unprocessable Entity` / `ValueError`).
2. **Timestamp Semantics:**
   - `observed_at`: Timestamp when the listing/price was observed in the source payload.
   - `fetched_at`: Timestamp when PropAgent AI ingested/fetched the listing into `listings`.
   - `updated_at`: Last confirmed update timestamp used for freshness classification (`fresh`, `current`, `stale`, `old`, `unknown`).
3. **Reliability Scoring (`compute_source_reliability`):**
   - `unrated`: `sample_size == 0`
   - `degraded`: `last_sync` older than `2 * stale_days` or `reliability_score < 0.45`
   - `established`: `sample_size >= 50` and `reliability_score >= 0.75`
   - `provisional`: all other active sources with `sample_size > 0`
4. **Canonical Persistence & Volume:** Ingestion writes canonical `Property`, `Listing` (`Decimal` `asking_price`), `ListingSnapshot`, and append-only `PropertyPriceHistory` (`Decimal` `observed_price`). Local development dataset (`house_prices.csv`) contains 99,499 raw rows (99,489 valid ingested).
