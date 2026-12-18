# Command-interface design tokens (audited 2026-12-18)

The HUD is plain HTML/CSS/JS served by `hud.py` — no framework runtime.
Tokens live as CSS custom properties on `:root` and are updated by JS on mode change.

## Color — Iron Man holographic terminal

| Token | Hex | Use |
|---|---|---|
| base | `#040509` | background |
| `--c` JARVIS | `#5ff2ff` | accent, wireframe orb, reticles, active chip |
| `--c` FRIDAY | `#ffb545` | accent, wireframe orb, reticles, active chip |
| `--c` ULTRON | `#ff453a` | accent, wireframe orb, reticles, active chip |
| text | `#d9f6ff` | command log, headings |
| muted | `#6f93a6` | labels, secondary text |
| line | `rgba(95,242,255,.22)` | borders, dividers |

axe-core WCAG 2.2 A/AA scan on the live HUD: **23 passes, 0 violations**, one
`color-contrast` "incomplete" (canvas/translucent surfaces needing manual review).

## Type
- `ui-monospace, "Cascadia Code", "SFMono-Regular", Consolas, "Liberation Mono", monospace`
- persona name 20px / 500 weight / 0.36em tracking; status 9px; log 11px; button 10px.
- Sentence case in status; uppercase for system labels; no emoji icons (CSS/SVG reticles only).

## Layout & motion
- Top status rail (brand / core / mode / clock), left persona rail, centered stage with
  canvas orb + reticle corners + dashed tick ring, bottom fixed command log + input.
- Stage shrinks at 720px and 560px viewport heights; console remains readable at 1280×495.
- `:focus-visible` 1px accent ring; press feedback `scale(.97)`; mode transitions 150–300 ms.
- Orb canvas rotation/dash offset only when `prefers-reduced-motion` is false;
  static frame redrawn once on persona color change when reduced motion is on.
- Scanline overlay animates slowly unless reduced motion; grid uses radial mask.

## Tooling surveyed
See `GITHUB-UIUX-RESEARCH.md`: Tailwind/daisyUI/Style Dictionary for tokens,
three.js/GSAP/wave.js for deeper orb work, axe-core + Playwright for validation.
