# Implementation Plan: Figma Dashboard Workspace

## Goal

Apply the supplied SaaS dashboard design to the authenticated workspace, dashboard, and offers views while keeping the existing Flask routes, permissions, database behavior, and form actions intact.

## Scope

- Update Jinja templates for the console and customer workspace shells, dashboard, offers page, and shared icons.
- Add local CSS tokens and responsive styles. Do not load Tailwind, icon, or font CDNs; the app's Content Security Policy blocks those assets.
- Keep navigation permission-scoped, preserve CSRF fields and existing route targets, and display only metrics already present in template context.
- Do not modify Python route or service logic.

## Work sequence

1. Inspect the current dashboard and offer route context, permissions, and chart integrations.
2. Replace the workspace shells and page templates with the adapted design.
3. Add matching local tokens and responsive CSS, then record the design decision.
4. Review the diff and report any limitations.

## Acceptance criteria

- Desktop workspace has a fixed 256 px navy sidebar and sticky white topbar; mobile navigation remains usable.
- Dashboard shows four requested KPI cards, sales activity, and waiting-list information without inventing unavailable rank or portfolio figures.
- Offers view has a working jump-to form, existing CSRF-protected submission and response actions, and a status-labelled offers table.
- Existing Flask routes, permission checks, and endpoint behavior remain unchanged.
