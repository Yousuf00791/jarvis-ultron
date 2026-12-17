# Command-deck design tokens (audited 2026-12-17)

The HUD is plain HTML/CSS/JS served by `hud.py` — no framework runtime.
Tokens live as CSS custom properties on `:root` and are updated by JS on mode change.

## Color (contrast measured against base `#04070e`)

| Token | Hex | Contrast | Use |
|---|---|---:|---|
| `--c` JARVIS | `#38bdf8` | 9.41:1 | accent, orb, active chip |
| `--c` FRIDAY | `#34d399` | 10.48:1 | accent, orb, active chip |
| `--c` ULTRON | `#fb7185` | 7.49:1 | accent, orb, active chip |
| text primary | `#e2e8f0` | 16.35:1 | messages, headings |
| text secondary | `#93a4bf` | 7.97:1 | tagline, labels |
| text hint | `#8497b4` | ~5.5:1 | helper line (raised from `#5f718d` 4.06:1 — below AA) |
| panel | `rgba(12,18,32,.72)` | — | conversation deck |
| line | `rgba(148,163,184,.18)` | — | borders/dividers |

All text pairs pass WCAG 2.2 AA (≥4.5:1). Color is never the only state cue:
the active mode is also named in text (`JARVIS mode`) and via `aria` state.

## Type
- `ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif`
- persona name 30px / 600 weight / 0.34em tracking; tagline 12px; messages 13px; hint 11px.
- Sentence case in messages; uppercase reserved for the brand and mode chips.

## Layout & motion
- Deck is fixed bottom center, max 760px; orb centered; compact-height media queries at 720px/560px.
- `:focus-visible` 2px accent ring; press feedback via `transform:scale(.97)`.
- Orb canvas animation uses `requestAnimationFrame` only when
  `prefers-reduced-motion` is false; otherwise a static frame is drawn and
  redrawn once on persona color change.
- Async chat replies show a `working…` bubble, replaced in place on response.

## Tooling surveyed (see `../Design-UIUX-GitHub-Research.md`)
- Runtime-free path: Tailwind compiled CSS + daisyUI + Style Dictionary tokens.
- If React is ever adopted: shadcn/ui + Radix Primitives (or Base UI); headless Ark UI for multi-framework.
- Validation: axe-core, Lighthouse, pa11y; Storybook/Playwright for visual regression.
