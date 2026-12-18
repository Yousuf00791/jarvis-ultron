# Cinematic Sci-Fi Bridge Implementation Plan

**Goal:** Replace the current holographic HUD with a full-bleed animated bridge: 3D particle scene, state-driven choreography, boot sequence, live telemetry, waveform, parallax and GSAP transitions.

**Architecture:** Keep stdlib `http.server` + bundled static assets. Extend `web/hud.js` with a three.js scene and GSAP timelines; add `/api/telemetry` backed by `actions.telemetry()`; rebuild `web/input.css` with glass panels and keyframe animations; regenerate assets via `scripts/build_hud.ps1`.

**Tech:** Tailwind 4 + daisyUI 5 + Style Dictionary + three.js 0.187 + GSAP 3.15 + axe-core/Playwright verification.

**Spec:** Approved design 2026-12-18 (Cinematic sci-fi bridge).

## Global Constraints
- Zero new npm dependencies; use installed stack only.
- Preserve all existing API endpoints; add `/api/telemetry` returning JSON only.
- Palette: base `#03060b`, JARVIS `#5ff2ff`, FRIDAY `#ffb545`, ULTRON `#ff453a`, thinking `#a78bfa`; text `#d9f6ff`, muted `#6f93a6`.
- Micro-interactions 150–300 ms; boot ≤1.5 s; `prefers-reduced-motion` disables loops/boot and renders a static frame.
- WCAG 2.2 AA text, focus-visible, aria-live log, labeled input. Log rendering uses textContent only.
- Static asset serving stays sandboxed to `src/jarvis_ultron/static/`.

## Review Focus
- Boot sequence must not block input or hide console for >1.5 s.
- Reduced motion: no RAF loop, no CSS animation, immediate panels.
- Telemetry endpoint must never raise on missing platform APIs.
- Mode switching still drives shared Assistant; waveform/state changes must not desync from `/api/state`.
- Full-viewport canvas must not cover panels (z-index layering) or hurt text contrast.

---

### Task 1: Telemetry API
- Files: `src/jarvis_ultron/actions.py` (add `telemetry()`, refactor `system_info()`), `src/jarvis_ultron/hud.py` (GET `/api/telemetry`), `tests/test_telemetry.py`.
- Steps: write failing tests for `telemetry()` keys and endpoint JSON; implement; run suite; commit.

### Task 2: Cinematic HUD
- Files: `web/tokens.json`, `web/input.css`, `web/hud.js`, `src/jarvis_ultron/hud.py` (`_PAGE`), `tests/test_cinematic.py`.
- Steps: failing tests for boot/parallax/waveform/telemetry markers; rewrite CSS/JS/HTML; rebuild assets; run suite, node --check, axe scan, browser screenshots; commit.

### Task 3: Live verification
- Restart assistant on port 8765, verify `/api/telemetry`, boot animation, mode switch, screenshots at 1440x900 and 1280x495, reduced-motion emulation.
