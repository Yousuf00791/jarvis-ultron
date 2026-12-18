# Energy Core design tokens (audited 2026-12-19)

The HUD is plain HTML/CSS/JS served by `hud.py`; visual assets are compiled by
`scripts/build_hud.ps1` into `src/jarvis_ultron/static/` (including vendored
`paper/` and `three-addons/` subtrees).

## Color (`web/tokens.json` → `static/tokens.css`)

| Token | Hex | Use |
|---|---|---|
| base | `#03060b` | deep space background |
| `--color-jarvis` | `#5ff2ff` | JARVIS accent |
| `--color-friday` | `#ffb545` | FRIDAY accent |
| `--color-ultron` | `#ff453a` | ULTRON accent |
| `--color-thinking` | `#a78bfa` | thinking-state core |
| text | `#d9f6ff` | transcript |
| muted | `#6f93a6` | labels |

axe-core WCAG 2.2 A/AA scan on the live HUD: **22 passes, 0 violations**,
one `color-contrast` incomplete for canvas/shader layers (manual review).

## Visual system
- **Backdrop:** `paper-design/shaders` `ShaderMount` with `godRaysFragmentShader`,
  dark uniforms, speed 0.12 (0 under reduced motion).
- **Orb:** three.js `ShaderMaterial` — Fresnel rim `pow(1-dot(N,V), k)`,
  additive scanlines, additive blending, inner dark sphere, wire core,
  4 dashed rings, 600 motes.
- **Post stack:** `EffectComposer` → `RenderPass` → `UnrealBloomPass` →
  custom chromatic-aberration `ShaderPass`.
- **Chrome:** minimal floating brand, status island, persona rail, telemetry chips,
  waveform, single-line transcript + command input. No large panels.

## Motion
- Boot: progress bar + mode rail reveal + core scale-in, with plain-timeout
  fallback that clears GSAP inline props when the ticker is throttled.
- idle / listening / thinking / speaking drive Fresnel, brightness, bloom,
  chromatic amount, orb scale and shader speed. Pointer parallax on camera/tilt.
- `prefers-reduced-motion`: shader speed 0, no RAF loop, no GSAP, boot hidden.

## References
`GITHUB-UIUX-RESEARCH.md`, `web/concepts/*.html` (5 visual concepts),
plan `docs/superpowers/plans/2026-12-18-energy-core.md`.
