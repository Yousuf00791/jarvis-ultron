# Cinematic bridge design tokens (audited 2026-12-18)

The HUD is plain HTML/CSS/JS served by `hud.py`; visual assets are compiled by
`scripts/build_hud.ps1` into `src/jarvis_ultron/static/`.

## Color (`web/tokens.json` → `static/tokens.css`)

| Token | Hex | Use |
|---|---|---|
| base | `#03060b` | deep space background |
| `--color-jarvis` | `#5ff2ff` | JARVIS accent |
| `--color-friday` | `#ffb545` | FRIDAY accent |
| `--color-ultron` | `#ff453a` | ULTRON accent |
| `--color-thinking` | `#a78bfa` | thinking-state core/scan |
| text | `#d9f6ff` | command log |
| muted | `#6f93a6` | labels, secondary text |

axe-core WCAG 2.2 A/AA scan on the live bridge: **23 passes, 0 violations**,
one `color-contrast` incomplete for canvas/translucent surfaces (manual review).

## Motion
- Boot: GSAP timeline, ≤1.5 s, progress bar + glass panel stagger + core scale-in.
- Idle: slow starfield/core/ring rotation, radar sweep, drifting particles.
- Listening: core expands, rings brighten, waveform quickens, motes grow.
- Thinking: core contracts, shifts violet, radar intensifies, waveform slows.
- Speaking: radial scale pulses, ring bursts, waveform fast/opaque, returns to idle.
- Micro-interactions 150–300 ms; parallax camera follows pointer with GSAP easing.
- `prefers-reduced-motion`: no RAF loop, no CSS animations, boot hidden immediately.

## Layout
Full-viewport three.js canvas (z0), scanline/grid overlays (z1), centered stage with
wireframe core + radar + reticles (z3), glass panels: top rail, left persona rail,
right live telemetry rail, bottom command console + waveform (z6). Responsive rules
at 900px width and 720/560px height hide/collapse side panels.

## Tooling surveyed
See `GITHUB-UIUX-RESEARCH.md`: Tailwind/daisyUI/Style Dictionary for tokens,
three.js/GSAP for scene and transitions, axe-core + Playwright for validation.
