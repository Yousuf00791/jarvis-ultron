# Holographic HUD Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (native) to implement this plan task-by-task.

**Goal:** Replace the current command-deck HUD with an Iron Man holographic terminal: wireframe orb, targeting reticles, scanlines, monospace type, left mode rail, bottom command console.

**Architecture:** Single-file change to `src/jarvis_ultron/hud.py` — replace the `_PAGE` HTML/CSS/JS string. Keep all HTTP endpoints (`/`, `/api/state`, `/api/mode`, `/api/chat`, `/api/trigger`, `/api/reminders`) and `_state()` unchanged so tests and voice loop keep working. No new dependencies; everything stays inline in the stdlib server.

**Tech Stack:** Python 3.11 stdlib `http.server`, inline HTML/CSS/Canvas2D/JS, existing Playwright/axe-core test harness.

**Spec:** Approved design in chat 2026-12-18 (Iron Man holographic direction).

## Global Constraints
- Zero new runtime dependencies; HUD must remain a single static string served by `hud.py`.
- Preserve API shapes exactly; `Assistant` thread-safety unchanged.
- Palette: bg `#040509`, JARVIS `#5ff2ff`, FRIDAY `#ffb545`, ULTRON `#ff453a`, text `#d9f6ff`, muted `#6f93a6`.
- Monospace UI font stack; uppercase tracked labels; no emoji icons (SVG/CSS reticles only).
- WCAG 2.2 AA text contrast ≥4.5:1, visible `:focus-visible`, `aria-live` log, labeled input, `prefers-reduced-motion` static frame.
- Micro-interactions 150–300 ms; canvas animation must be interruptible by mode change.

## Review Focus
- Short viewport (<560px height): reticle/orb must not cover console — test by browser screenshot at 1280×495.
- Reduced-motion: no `requestAnimationFrame` loop; orb redrawn once on color change.
- Contrast of muted `#6f93a6` and amber `#ffb545` on `#040509` — manual math + axe scan.
- API mode switching via HUD buttons must still drive the shared `Assistant`.
- Async chat reply must show pending state and replace in place, not append twice.

---

### Task 1: Replace HUD page with holographic terminal UI

**Files:**
- Modify: `src/jarvis_ultron/hud.py:9-133` (`_PAGE`)
- Test: `tests/test_hud.py`, `tests/test_batch3.py` (existing endpoint tests)

**Interfaces:**
- Consumes: `_state(assistant)` dict with `mode/display/color/tagline/greeting/autonomy`.
- Produces: same endpoints; `_PAGE` string with new UI.

- [ ] **Step 1: Write/reuse failing check** — assert `_PAGE` contains `STARK` brand, reticle markup, `aria-live`, `prefers-reduced-motion`, and no command-deck class.
- [ ] **Step 2: Run check** — expect FAIL before edit.
- [ ] **Step 3: Replace `_PAGE`** with holographic layout: status rail, left mode rail, canvas orb with reticles/ticks, bottom terminal console; retain refresh/chat/mode JS with pending state and reduced-motion guard.
- [ ] **Step 4: Verify** — `node --check` on extracted script; `python -m unittest discover -s tests` (76 tests); axe-core scan on live HUD; browser screenshot at 1280×495 and 1440×900.
- [ ] **Step 5: Commit** — `git commit -m "feat(hud): Iron Man holographic terminal redesign"`.

### Task 2: Restart live assistant with new HUD
- [ ] Stop port-8765 process, relaunch same flags (`--brain ollama --listen --whisper-model tiny --tts piper --stream --barge-in --hud 8765 --db data/live.db`), open browser, verify `/api/state` and a HUD mode click.
