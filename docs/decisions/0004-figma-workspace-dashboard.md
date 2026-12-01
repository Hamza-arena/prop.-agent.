# ADR 0004: Figma Workspace Dashboard Styling

## Status

Accepted

## Context

The requested dashboard reference uses a 256 px dark sidebar, a sticky workspace topbar, KPI cards, sales activity, waiting-list information, and an offer workflow. The sample markup depends on Tailwind and icon CDNs, while the application CSP blocks those stylesheets and the project uses locally hosted frontend assets.

## Decision

- Implement the workspace shell, dashboard, and offer view with Jinja templates and local CSS tokens.
- Keep route handlers, services, permissions, form actions, and CSRF behavior unchanged.
- Retain the existing dashboard analytics in a collapsed section so the redesigned first view does not remove them.
- Do not use external CDNs or inline scripts/styles.
- Show only values available in the current template context. The dashboard links to per-offer waiting-list ranks instead of inventing one aggregate rank; portfolio value is explicitly described as recorded sales value.

## Consequences

- The workspace design works under the existing Content Security Policy and remains responsive without a Tailwind runtime.
- Existing backend routes and data behavior stay unchanged.
- The request-specific Figma palette is scoped to the authenticated workspace styles; other templates retain their existing token styling.
