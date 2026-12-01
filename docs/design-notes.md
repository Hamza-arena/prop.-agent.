# PropAgent AI — Design Notes (`docs/design-notes.md`)

## Direction & Token Decisions
- **Chosen Direction:** Direction A ("Survey Sheet") — `--paper: #F2F4EF`, `--surface: #FFFFFF`, `--surface-2: #E9EDE6`, `--ink: #1B2B34`, `--primary: #0F5C4D`, `--signal: #D99A00`.
- **Self-Hosted Assets:** Replaced `cdn.tailwindcss.com` and `cdn.jsdelivr.net` with self-hosted `static/css/tokens.css`, `static/css/app.css`, `static/js/ui.js`, `static/js/chart-theme.js`, and vendored `static/js/chart.umd.min.js`.
- **Rejected Generic Patterns:**
  - Dropped `rounded-xl shadow-sm` white cards everywhere in favor of 1 px `--line` bordered surfaces (`--r-1`/`--r-2` radii) and `--shadow-pop` reserved for popovers/modals.
  - Replaced middle-dot `A · B · C` strings, uppercase tracked labels, and `→` arrows on buttons with sentence-case labels and verb-only buttons.
  - Split `base.html` into `layouts/portal.html`, `layouts/console.html` (with collapsible left rail & locked Co-Admin state), and `layouts/auth.html` (responsive public entry and sign-in panels).
- **Public entry and sign-in:** Reworked the landing and sign-in pages around the Survey Sheet tokens, with clear account actions, responsive layout, and explicit estimate/data caveats. Failed sign-ins retain the email for correction. The local backend now points to the migrated development SQLite database so registration and sign-in do not hit the stale legacy database.
- **Dashboard workspace:** Added the requested Figma-style workspace shell and dashboard/offer views using locally hosted CSS tokens. Navigation stays permission-scoped, property search uses the existing discovery route, and all forms retain their existing Flask actions and CSRF fields. No external Tailwind, icon, or font CDN is used because the app's content security policy blocks those assets.
- **Offer quick action:** Added a right-side offer drawer shared by portal and console layouts. HTMX is pinned to 2.0.11 with SRI; the drawer behavior uses a self-hosted script to comply with the current CSP and no-inline-script rule. Offers are inserted into the dashboard or offer table after the existing offer service commits successfully.
- **Placeholder navigation:** Demo fragment links in shared button/tab macros receive disabled styling, a `Coming Soon` title, and disabled accessibility attributes. Application navigation continues to use registered Flask endpoints.
