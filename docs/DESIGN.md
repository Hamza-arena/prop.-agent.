# PropAgent AI — Design System (`docs/DESIGN.md`)

## 1. Subject and audience (what the design is built around)

PropAgent is a Pakistan real-estate platform with two very different audiences:

- **Customers (portal):** buyers and investors comparing properties. They want to see a property, understand whether the price is fair, and make an offer. Mood: clear, trustworthy, calm.
- **Sales agents and admins (console):** people who work in it all day with many records. They want dense, scannable tables, a clear "what needs my attention" view, and fast actions. Mood: efficient, precise.

Their shared vocabulary: asking price, estimated range, Marla/Kanal, lakh/crore, offers, installments, overdue. The design takes its details from this: **tabular figures for money, lakh/crore formatting, ranges instead of single numbers, plot sizes in Marla.**

## 2. Design direction `DESIGN_DIRECTION = A`

### Direction A — "Survey Sheet" (recommended)
Inspired by land-survey sheets and registry papers: quiet paper-like background, fine ruled lines, one deep green, one marigold signal colour. The **memorable element is the price band bar** (section 7): a horizontal bar that shows the estimated range, with the asking price marked on it. It appears on property cards, property detail, offers and reports, and nowhere else is heavily decorated.

## 3. Colour tokens (Direction A)

| Token | Hex | Use |
|---|---|---|
| `--paper` | `#F2F4EF` | page background (cool, slightly green grey; not cream) |
| `--surface` | `#FFFFFF` | tables, forms, panels |
| `--surface-2` | `#E9EDE6` | table header, quiet fills |
| `--ink` | `#1B2B34` | main text |
| `--ink-2` | `#4A5A63` | secondary text |
| `--ink-3` | `#5F6F77` | hints, disabled labels |
| `--line` | `#D3DAD1` | borders and dividers |
| `--line-strong` | `#B5BFB4` | inputs, emphasis dividers |
| `--primary` | `#0F5C4D` | primary buttons, links, active navigation |
| `--primary-hover` | `#0B4A3E` | hover |
| `--primary-tint` | `#DCEBE6` | selected rows, soft highlights |
| `--signal` | `#D99A00` | value and activity highlights (the asking-price marker, reserved status). Use as a fill with `--ink` text, never as small text on white |
| `--signal-tint` | `#FBEFCB` | soft signal background |
| `--ok` | `#2E7D4F` | available, paid |
| `--warn` | `#9A5B00` | expiring, partial |
| `--danger` | `#B3261E` | overdue, destructive |
| `--info` | `#2A5C8A` | informational |

Rules: no gradients as decoration, no tinted near-black as pure black, and **colour never carries meaning alone** (status always has text and an icon). Verify contrast with an automated check; the target is WCAG AA.

## 4. Typography

- **Display (portal headings, property titles, reports):** *Source Serif 4*, weights 600 and 700, line-height 1.25.
- **UI and body:** *IBM Plex Sans*, weights 400, 500, 600, line-height 1.5. Use `font-variant-numeric: tabular-nums` on every number, price and table column.
- **Urdu text:** *Noto Nastaliq Urdu*, line-height 2, used when `lang="ur"`. Layout uses logical CSS properties (`margin-inline`, `padding-inline`, `text-align: start`) so right-to-left can be added later.
- **Fonts are self-hosted** as `woff2` in `static/fonts/` (`font-display: swap`).
- **Scale:** 13, 15 (console base), 17 (portal base), 21, 28, 38 px. Line length under 75 characters in running text.
- Headings use sentence case. No tracked-out all-caps labels. No single word in a headline set in a different colour or italic.

## 5. Space, shape, depth, motion

- **Spacing:** 4 px base: 4, 8, 12, 16, 24, 32, 48, 64.
- **Radius with a purpose:** 2 px for inputs and table cells, 6 px for buttons and badges, 12 px only for modals and image frames.
- **Depth:** borders first. Use `--shadow-pop` (`0 8px 24px rgb(27 43 52 / .14)`) only for menus, modals and toasts. Normal panels have a 1 px `--line` border and no shadow.
- **Motion:** none by default. Allowed: 120 ms state change on user action and one first-load reveal on discover. Respect `prefers-reduced-motion`.

## 6. Starter `static/css/tokens.css`

```css
:root {
  --paper:#F2F4EF; --surface:#FFFFFF; --surface-2:#E9EDE6;
  --ink:#1B2B34; --ink-2:#4A5A63; --ink-3:#5F6F77;
  --line:#D3DAD1; --line-strong:#B5BFB4;
  --primary:#0F5C4D; --primary-hover:#0B4A3E; --primary-tint:#DCEBE6;
  --signal:#D99A00; --signal-tint:#FBEFCB;
  --ok:#2E7D4F; --warn:#9A5B00; --danger:#B3261E; --info:#2A5C8A;

  --font-display:"Source Serif 4", Georgia, serif;
  --font-ui:"IBM Plex Sans", system-ui, -apple-system, "Segoe UI", sans-serif;
  --font-urdu:"Noto Nastaliq Urdu", serif;

  --fs-0:.8125rem; --fs-1:.9375rem; --fs-2:1.0625rem;
  --fs-3:1.3125rem; --fs-4:1.75rem; --fs-5:2.375rem;

  --s-1:.25rem; --s-2:.5rem; --s-3:.75rem; --s-4:1rem;
  --s-6:1.5rem; --s-8:2rem; --s-12:3rem; --s-16:4rem;

  --r-1:2px; --r-2:6px; --r-3:12px;
  --shadow-pop:0 8px 24px rgb(27 43 52 / .14);
  --dur:120ms; --ease:cubic-bezier(.2,0,0,1);
}
body { font-family:var(--font-ui); color:var(--ink); background:var(--paper); line-height:1.5; }
.num, td.num, th.num { font-variant-numeric:tabular-nums; text-align:end; }
:focus-visible { outline:2px solid var(--primary); outline-offset:2px; }
@media (prefers-reduced-motion:reduce){ *{animation:none!important; transition:none!important} }
```

## 7. Memorable element: the price band bar

Macro `price_band(low, mid, high, asking, confidence, n_comps, updated_at)` in `templates/macros/ui.html`:
- Displays **"Below / Within / Above the estimated range"** (or **"Not enough data to estimate"**), confidence, comparable count, and freshness.
- Labels intervals **"Indicative range"** if observed coverage is below target, and marks demo values **"Illustrative, not real market data"**.

## 8. Components (`templates/macros/ui.html`), Layouts, Copy, Banned Patterns, Quality Floor & Guardrails

- All components live in `templates/macros/ui.html`.
- No raw hex values, inline styles, or inline scripts in templates.
- `/dev/styleguide` (disabled when `APP_ENV=production`) renders every component in every state.
- `make ui-check` enforces guardrails in CI.
- `docs/design-notes.md` records visual decisions and rejected attempts.
