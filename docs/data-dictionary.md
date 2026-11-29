# Data Dictionary (`PropAgent AI`)

## Core Conventions
- **Currency (`price_pkr`):** Stored as integer Pakistani Rupees (PKR). Represents **asking price**, never confirmed transaction price.
- **Area (`area_sqft`, `original_area_value`, `original_area_unit`):** Normalized to square feet using the society-specific `marla_sqft` defined in `locations` (e.g., `272.25` in DHA Lahore, `225.0` in Bahria Town / Gulberg / Johar Town). Original values are always preserved.
- **Provenance:** Every market/listing table carries `source_id`, `observed_at`, and `created_at`.
- **Synthetic Watermark:** `properties.is_synthetic = true` marks seeded/illustrative records.

## Tables
- `locations` & `location_aliases`: Canonical City → Society → Phase → Block → Street hierarchy, centroids, bounding boxes, and society-level `marla_sqft` / `kanal_marlas`.
- `data_sources` & `ingestion_jobs`: Registered feeds/uploads with license/terms notes, reliability scores, and batch job counters.
- `raw_listings`: Immutable original payloads (`payload_hash`, `raw_payload`).
- `properties`: Canonical normalized records with `completeness_score`, `duplicate_cluster_id`, `is_canonical`, `is_outlier`, `is_synthetic`, and `last_updated`.
- `listing_snapshots`: Time-series price/status observations.
- `property_features` & `property_embeddings`: Materialized ML features and 384-d `pgvector` embeddings.
- `comparables`, `valuations`, `rent_estimates`: Valuation evidence, intervals, and model versions.
- `cost_profiles` & `investment_scenarios`: Editable tax/cost assumptions (placeholders clearly flagged) and saved simulations.
- `risk_flags`, `documents`, `document_extractions`: Investigation signals and OCR field extractions with confidence.
- `research_sessions`, `agent_runs`, `agent_steps`, `reports`: Multi-agent audit trails and downloadable reports.
- `users`, `roles`, `consent_records`, `audit_log`, `saved_properties`, `saved_searches`, `alerts`, `feedback`, `review_queue`, `model_registry`, `eval_runs`.
