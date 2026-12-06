# PropAgent AI — Executive UI & Feature Replacement Prompt (Aligned with SRS v1.0 / v2.4.3)

Use this prompt to replace the legacy UI and align every screen with the **29-page PropAgent AI Software Requirements Specification & System Architecture** and all **Phases 0–13 backend capabilities**.

---

## Master Prompt

> You are redesigning and upgrading the complete **PropAgent AI** web interface (`backend/app/web/templates/` + `backend/app/web/static/css/`) to executive/management-grade quality, replacing legacy layouts with the exact visual identity, navigation, and 10-screen architecture defined in the **PropAgent AI SRS & System Architecture (v1.0)**:
>
> ### 1. Visual Design System (SRS Brand Identity)
> - **Color Palette:**
>   - Primary Forest Emerald: `#14532D` / `#0F3F23` (rail, primary actions, architectural headers)
>   - Secondary Emerald Mint: `#DCFCE7` / `#F0FDF4` (active badges, soft callouts, architecture cards)
>   - Executive Gold / Amber Accent: `#B45309` / `#D97706` (workflow step pills: `SEARCH • ANALYZE • EVALUATE • COMPARE • DECIDE`, highlight markers)
>   - Neutral Surface Palette: Crisp White `#FFFFFF` cards over Soft Sage-Gray `#F8FAF9` canvas, Slate-Ink `#0F172A` headings, `#475569` body copy, `#E2E8F0` hairline borders.
> - **Typography & Hierarchy:** Clean modern sans-serif (`Inter` / system UI stack) paired with tabular numerals for PKR Lakh/Crore figures, clear executive KPI strip cards, dark-emerald table headers (`#14532D` text-white), and generous breathing room.
> - **Status & Guardrail Semantics (Never color-only):** Always pair badges with explicit text labels (`Current`, `Stale`, `Needs Review`, `Provisional`, `Unrated`, `Illustrative — not real market data`). Never use `"Verified"`, `"Safe"`, `"Guaranteed"`, or `"Fraud"`.
>
> ### 2. Navigation & All 10 Core Screens (SRS Section 9)
> Organize the workspace around the **5-stage intelligence bar** (`SEARCH • ANALYZE • EVALUATE • COMPARE • DECIDE`) and wire every screen to the live **v2.4.3 services/endpoints**:
> 1. **Homepage (`/`)**: Executive hero with value proposition, global search + AI prompt bar, city entry points (Lahore pilot + expandable), featured/verified sample listings, and explicit platform limitations banner.
> 2. **Explore Properties (`/discover`)**: Hard-filter-first search bar (city, area, purpose, type, PKR budget, Marla/Kanal/sq ft size, bedrooms), sort semantics (`relevance`, `price_asc`, `price_desc`, `freshness`, `yield`), List/Map toggle (Leaflet), source & freshness badges, and relaxed filter suggestions on zero results.
> 3. **Property Detail (`/properties/<id>`)**: Gallery, asking-price display (PKR Lakh/Crore + exact tooltip), normalized + original units, Leaflet map, provenance/timestamp, and 1-click **Ask AI** (passing property context), **Save to Watchlist**, **Compare (2–5)**, **Run Valuation**, and **Simulate Investment**.
> 4. **AI Research Assistant (`/assistant`)**: Left conversation history + title search (`q`), SSE live task progress (`idle -> collecting_context -> planning -> running -> completed/partial/needs_review`), grounded property cards with `[evidence_id]` citations, **Memory Control Drawer** (global + per-conversation toggles, encrypted memory list/edit/delete, `refresh-context`, `delete summary`), thumbs-up/down feedback (`trace_id`), and 1-click Report generation.
> 5. **Valuation Lab (`/valuation`)**: Property selector or attribute form, ML asking-price estimate + conformal lower/upper range, price/sq ft, comparable records, public-safe model version metadata, segment coverage, and explicit asking-price limitations.
> 6. **Investment Simulator (`/simulator`)**: Editable pure-`Decimal` assumptions (`purchase_price_pkr`, `monthly_rent_pkr`, `transaction_cost_pct`, `annual_maintenance_pkr`, `annual_property_tax_pkr`, `vacancy_rate_pct`, financing), Gross/Net Yield, Monthly Cash Flow, Cash-on-Cash ROI, saved scenarios + side-by-side comparison, and G-14 yield comparability gate warning/override.
> 7. **Risk Intelligence (`/documents` & `/risk`)**: Consent-gated document upload (`Document Completeness & Red-Flag Extraction`), 100% CNIC-masked OCR field extraction table with confidence badges & inline user correction, `T-ANOM-PRICE` / `T-ANOM-DUP` (`needs_review`), two-phase deletion tracker (`status` + `backup_purge_status`), and non-legal-verification disclaimer.
> 8. **Comparison (`/compare`)**: 2–5 properties side-by-side with normalized Marla/Kanal/sq ft units, missing fields marked `Not available`, and export/save to report.
> 9. **Dashboard (`/dashboard`)**: Executive KPI cards, recent saved searches, watchlists, conversations, versioned reports (`v1`, `v2`, ...), notifications & preference toggles, and personalized feed.
> 10. **Admin Console (`/admin/*`)**: Source authorization & ingestion jobs, curator assignment-scoped `ReviewQueue`, `ModelRegistry` version monitor (public vs internal split), agent run traces (`trace_id`), city onboarding wizard, and immutable `AuditLog`.
>
> ### 3. Quality & Regression Gates
> - Keep all existing `test_ui_design_system.py` (46+ templates), `test_flask_parity.py`, `ruff`, `mypy`, and `pytest` checks 100% green.
> - Responsive desktop/tablet/mobile layouts with keyboard-accessible navigation, explicit contrast, and zero unescaped user/listing HTML.
