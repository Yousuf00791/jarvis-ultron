# Energy Core Implementation Plan

**Goal:** Replace the cinematic bridge HUD with the Energy Core design: Paper Shaders god-ray backdrop, Fresnel/scanline hologram orb with UnrealBloom + chromatic aberration, minimal floating chrome, status island, live transcript line.

**Architecture:** Static assets only. `paper-design/shaders` drives the full-viewport backdrop via `ShaderMount`; three.js custom `ShaderMaterial` renders the orb; `EffectComposer` → `RenderPass` → `UnrealBloomPass` → chromatic `ShaderPass` post stack. GSAP choreographs state. Python stdlib server serves everything from `src/jarvis_ultron/static/` (including copied paper/ three-addons/ subtrees). All API endpoints retained.

**Tech:** paper-shaders 0.0.84, three 0.187, GSAP 3.15, Tailwind/daisyUI/Style Dictionary, axe/Playwright.

**Spec:** Approved 2026-12-18 "Yes — with Fresnel + bloom".

## Global Constraints
- No new runtime services; only static files. Zero CDN.
- Preserve `/api/state`, `/api/telemetry`, `/api/reminders`, `/api/chat`, `/api/mode`.
- Palette: base `#03060b`, JARVIS `#5ff2ff`, FRIDAY `#ffb545`, ULTRON `#ff453a`, thinking `#a78bfa`.
- `prefers-reduced-motion`: shader speed 0, no GSAP/Raf loops, static frame.
- WCAG AA text, focus-visible, aria-live log, textContent-only log rendering.
- Build script must copy `@paper-design/shaders/dist` → `static/paper/` and `three/examples/jsm/{postprocessing,shaders}` → `static/three-addons/`.

## Review Focus
- Postprocessing imports resolve locally (no 404s).
- God-ray texture fully loaded before ShaderMount.
- Fresnel orb remains readable with bloom; chromatic aberration subtle.
- Minimal chrome does not hide transcript/input; status island announces state.
- Reduced motion path verified.

### Task 1: Energy Core HUD
- Files: `web/hud.js`, `web/input.css`, `web/tokens.json`, `web/classes.html`, `scripts/build_hud.ps1`, `src/jarvis_ultron/hud.py`, `tests/test_energy.py`.
- Tests first: markers for `ShaderMount`, `godRays`, `fresnel`, `UnrealBloomPass`, `ShaderPass`, `status-island`, `paper/`, `three-addons/`.
- Verify: 90+ tests, node --check, axe, screenshots desktop/short/reduced, mode click.
