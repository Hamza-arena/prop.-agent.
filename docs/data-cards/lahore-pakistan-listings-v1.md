# Data Card — Pakistan Residential Listings (`lahore-pakistan-listings-v1`)

- **Version:** `v1.0` (Phase 2)
- **Cities Covered:** Lahore, Islamabad, Karachi, Rawalpindi, Faisalabad
- **Primary Unit Semantics:** Area normalized to `area_sqft` (default `1 Marla = 272.25 sq ft`, configurable per area via `area_unit_definitions`); prices stored as exact integer PKR / `Numeric(14, 2)` `Decimal` asking prices (never transaction prices).
- **Volume:** 99,499 raw CSV rows (`house_prices.csv`), 99,489 valid rows after positive price & area validation.
- **Deduplication & Outliers:** `cluster_duplicates()` groups near-identical records within canonical locations; `screen_price_outliers()` flags statistical price-per-sqft anomalies for review (`is_outlier=True`).
- **Known Limitations:**
  - Asking prices only; not confirmed transaction prices.
  - Some legacy/CSV records lack latitude/longitude (`geocode_confidence=0.0`) and `bedrooms`/`bathrooms` on plots (`None`).
  - Raw CSV files are development/local inputs and are not represented as verified government/legal records.
