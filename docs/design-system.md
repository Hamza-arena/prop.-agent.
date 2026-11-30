# PropAgent AI — Design System Guide (`docs/design-system.md`)

- **Tokens:** Defined once in [tokens.css](file:///d:/real%20state/backend/app/web/static/css/tokens.css) (Direction A: Survey Sheet).
- **Stylesheet:** [app.css](file:///d:/real%20state/backend/app/web/static/css/app.css) consumes only CSS custom properties from `tokens.css`.
- **Macros:** All shared UI primitives live in [macros/ui.html](file:///d:/real%20state/backend/app/web/templates/macros/ui.html).
- **Charts:** Shared Chart.js theme in [chart-theme.js](file:///d:/real%20state/backend/app/web/static/js/chart-theme.js) with vendored `chart.umd.min.js`.
- **Styleguide:** `/dev/styleguide` (enabled in dev/test, returns `404` in production).
- **Guardrail:** Run `python backend/scripts/ui_check.py` (or `make ui-check`).
