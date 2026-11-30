# PropAgent AI — UI Audit (`docs/ui-audit.md`)

Audited all 34 Jinja2 templates in `backend/app/web/templates/` against `docs/DESIGN.md` (Direction A — "Survey Sheet").

## Top Cross-Cutting Findings
1. **CDN Tailwind + Inline Scripts:** `base.html` loads `https://cdn.tailwindcss.com` and uses an inline `<script>` for `tailwind.config`, plus `onchange="this.form.submit()"`, which conflicts with strict production CSP (`script-src 'self'`).
2. **Flat Navigation Overload:** Authenticated users see up to 18 horizontal links in `<header>` instead of a clean Portal top bar (for customers) vs. a collapsible Console left rail (for agents/admins).
3. **No Shared Component Macros:** Every page hand-writes `<button>`, `<table>`, `<input>`, status pills, and empty states with inconsistent padding, borders, and rounded-xl shadows.
4. **Missing Memorable Element (`price_band`):** Property cards, property detail, and offers lack the signature horizontal price band bar (`Estimated range` + `--signal` asking-price marker + verdict).
5. **External Chart.js CDN & No Table Toggle:** `portal/dashboard.html` loads Chart.js from `cdn.jsdelivr.net` without a shared `chart-theme.js` or `"View as table"` toggle.
6. **Auth Pages Share Main Navbar:** `login.html`, `register.html`, `forgot.html`, `reset.html` render the full app header instead of a centred `layouts/auth.html`.

## Template Inventory (34 Templates)
- **Base / Errors:** `base.html`, `errors/error.html`
- **Auth (7):** `auth/landing.html`, `auth/login.html`, `auth/register.html`, `auth/forgot.html`, `auth/reset.html`, `auth/profile.html`, `auth/sessions.html`
- **Portal (9):** `portal/home.html`, `portal/dashboard.html`, `portal/discover.html`, `portal/property_detail.html`, `portal/compare.html`, `portal/simulator.html`, `portal/assistant.html`, `portal/documents.html`, `portal/settings.html`
- **Console / CRM / Sales (7):** `console/home.html`, `console/properties.html`, `crm/customers.html`, `crm/customer_360.html`, `sales/offers.html`, `sales/sales.html`, `sales/payments.html`
- **Admin (9):** `admin/users.html`, `admin/co_admin.html`, `admin/roles.html`, `admin/cities.html`, `admin/ingestion.html`, `admin/review_queue.html`, `admin/models.html`, `admin/audit.html`, `admin/crud.html`
