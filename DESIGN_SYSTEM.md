# Design System — ChainNCheck

Tone: **calm, governmental, trustworthy, data-dense.** Engineers spend hours in it — favour
legibility and density over decoration. Built on Tailwind + shadcn/ui; tokens as CSS variables.

## 1. Color tokens

| Token | Light | Dark | Use |
|---|---|---|---|
| `--bg` | `#F7F8FA` | `#0F1216` | App background |
| `--surface` | `#FFFFFF` | `#171B21` | Cards, panels |
| `--border` | `#E3E6EB` | `#2A3039` | Dividers |
| `--text` | `#14181F` | `#E8EBF0` | Body |
| `--text-muted` | `#5B6473` | `#9AA3B2` | Secondary |
| `--primary` | `#1F4E8C` | `#5B8FD6` | Actions, links (highway-sign blue) |
| `--accent` | `#0F7B6C` | `#3CC0AA` | Positive / accepted |

### Severity (never color alone — always icon + label)

| Severity | Token | Light | Icon |
|---|---|---|---|
| Critical | `--sev-critical` | `#B42318` | octagon-alert |
| Major | `--sev-major` | `#C4590A` | triangle-alert |
| Minor | `--sev-minor` | `#A27B00` | circle-alert |
| Info | `--sev-info` | `#2E6BB0` | info |

### Finding status
Open (outline) · Accepted (accent fill) · Rejected (muted, strikethrough title) · Edited (primary dot) · Stale (dashed border).

All text/background pairs meet **WCAG AA** (≥ 4.5:1).

## 2. Typography

- UI: **Inter** (Noto Sans Devanagari fallback for Hindi).
- Numbers/chainage/code refs: **JetBrains Mono**, tabular figures.
- Scale: 12 / 13 (dense tables) / 14 (body) / 16 / 20 / 24 / 32.
- Chainage always formatted `km 123+450`.

## 3. Spacing, radius, elevation

4-px grid (`4, 8, 12, 16, 24, 32`). Radius `6px` (inputs, cards), `999px` (badges).
Elevation: border-first; shadow only for popovers/dialogs.

## 4. Layout

```
┌─────────────────────────────────────────────────────────────────┐
│ Top bar: project · stage · run status · export                  │
├──────────┬──────────────────────────────┬───────────────────────┤
│ Nav      │ Findings list (filters,      │ Evidence viewer       │
│ (sections│ grouped)                     │ (PDF page + highlight,│
│ checks,  │                              │ rule, computed vs     │
│ facts)   │                              │ reported, actions)    │
├──────────┴──────────────────────────────┴───────────────────────┤
│ Chainage strip (collapsible)                                    │
└─────────────────────────────────────────────────────────────────┘
```
Min supported width 1280 px (desktop tool). Panels resizable.

## 5. Core components

| Component | Spec |
|---|---|
| `SeverityBadge` | icon + label, 12 px, filled tint background |
| `FindingCard` | rule ID (mono), title, chainage, severity, status, 2-line message, evidence count |
| `EvidenceViewer` | PDF.js page, highlight rects (`--primary` 25 % fill, 2 px border); multiple evidence tabs ("Reported", "Conflicting"); zoom; jump to page |
| `ComputedVsReported` | two-column mono table: reported · expected/limit · Δ · rule formula |
| `ChainageStrip` | horizontal SVG; km ticks; tracks: segments (lane config), structures (glyph by type), curves, gradients, LA status, findings (severity pins). Click a pin → opens finding |
| `FactRow` | key, value+unit, confidence meter, source link, edit |
| `PipelineStepper` | stages with per-document progress, error states |
| `ScoreTile` | completeness % / open criticals / cost-per-km vs band |
| `CommentEditor` | textarea with template variables preserved, char count |

## 6. Interaction rules

- Keyboard first: `j/k` next/prev finding, `a` accept, `r` reject, `e` edit, `/` search.
- Optimistic updates for reviewer actions with undo toast (5 s).
- Every number shown has a hover → source page link.
- Empty states explain *why* ("No structures extracted — check Structures chapter classification").
- Loading: skeletons, never spinners > 1 s without text.

## 7. Accessibility

AA contrast, visible focus rings (`2px --primary`), all icons labelled, highlights also
announced via evidence list, no color-only meaning.
