# Current ORM to v2.4.3 Entity Gap Report

**Generated:** 2026-12-06 (workspace snapshot)  
**Specification target:** 45 canonical entities (23 SRS entities + 22 Master Spec extensions)  
**Current SQLAlchemy metadata:** 102 registered tables after the additive v2.4.3 migration models  
**Purpose:** migration planning only; no ORM/table was renamed, dropped, or backfilled.

## Reconciliation result

- 44 canonical names exist directly in current ORM metadata.
- `model_versions` has one documented canonical alias, `model_registry`; the physical current table is `model_registry`.
- All 45 canonical entities resolve after applying the documented alias; no canonical entity is missing.
- 57 current physical tables are outside the canonical-name set or are legacy names. They remain preserved until their data, foreign keys, runtime references, and downgrade path are reviewed.

### Canonical entities found directly

`agent_runs`, `alerts`, `areas`, `consent_records`, `data_sources`, `document_extractions`, `documents`, `listing_snapshots`, `listings`, `media`, `notifications`, `permissions`, `properties`, `property_embeddings`, `property_media`, `reports`, `review_queue`, `role_permissions`, `roles`, `saved_properties`, `user_sessions`, `users`, `valuations`.

### Current extra or legacy physical tables

`agent_steps`, `amenities`, `app_settings`, `area_unit_definitions`, `audit_log`, `bookings`, `cities`, `city_settings`, `commissions`, `comparables`, `comparison_items`, `comparison_sets`, `cost_profiles`, `customer_activity`, `customer_contacts`, `customer_identity`, `customer_notes`, `customer_preferences`, `customers`, `duplicate_clusters`, `email_outbox`, `eval_runs`, `feedback`, `ingestion_jobs`, `inquiries`, `installments`, `investment_scenarios`, `lead_sources`, `location_aliases`, `locations`, `login_attempts`, `nearby_places`, `offer_events`, `offers`, `password_reset_tokens`, `payment_plans`, `payments`, `property_amenities`, `property_features`, `property_images`, `property_status_history`, `property_types`, `raw_listings`, `receipts`, `refunds`, `rent_estimates`, `research_sessions`, `risk_flags`, `sale_cancellations`, `sales`, `saved_searches`, `sub_areas`, `user_city_scopes`, `user_permission_overrides`, `user_quotas`, `viewings`, `waiting_list_entries`.

## Migration rule

The Master Spec's aliases (`model_registry`, `saved_items`, `watchlist_items`) are the only approved aliases in this registry. Similar-sounding legacy entities such as `research_sessions`/`conversations`, `agent_steps`/`agent_tasks`, `risk_flags`/`risk_findings`, `saved_searches`/`search_history`, and `property_images`/`property_media` are **not** treated as equivalent without a reviewed field/data/API mapping. Migrations must be additive or data-preserving until such mappings are approved and tested.

## Validation evidence

The counts above were read from `Base.metadata.tables` after importing the current model package and compared against `docs/schema/entity_registry.yaml`: 102 physical ORM tables, 44 direct canonical names, one documented `model_registry` alias for `model_versions`, and no unresolved canonical entities. Additive revisions `a243pm000001` and `498b640c4efc` add the missing canonical schema while preserving legacy tables; the legacy `property_images` table and its rows remain unchanged. A disposable SQLite database was upgraded from the pre-change revision, seeded with legacy `roles` and `model_registry` rows, upgraded to head, and downgraded; the seeded rows survived. Downgrade guards refused to remove populated `audit_logs` and media data. A separate characterization inserts duplicate legacy saved-property pairs, proves the old schema permits them, and proves the new migration refuses before its DDL while leaving both rows intact. PostgreSQL migration/trigger execution is pending because no PostgreSQL server or Docker CLI is available in the current environment. The package's 45-entity, 110-operation, 77-row static consistency check passes. This report does not claim PostgreSQL execution or owner approval.
