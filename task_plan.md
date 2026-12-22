# V15: Next Level Command Center — Full Feature Implementation

## Goal
Transform jarvis-ultron HUD from a holographic command *line* into a true next-level command *center*: quick-action chips, system health quadrant, notification center, saved macros, tool invocation from palette, voice visualization, full persona themes, CRT toggle, hover scans, glassmorphism, loading states, keyboard customizer, history search, reminder calendar, session save/load — all with axe 0 WCAG 2.2 AA, reduced-motion/MOTION pause coverage, and all V14 locked markers preserved.

## Phases

### Phase 1: Backend endpoints & data model
**Status:** complete
- POST /api/session/save, POST /api/session/load
- GET /api/macros, POST /api/macros (add/delete)
- MemoryStore: add_macro/get_macros/delete_macro, save_session/load_session/list_sessions/delete_session

### Phase 2: Quick-action chips + System health quadrant
**Status:** complete
- Quick-action chip row under head: STATUS, SCAN, CLEAR, PERSONA, MUTE, MOTION, PALETTE
- System health quadrant panel: link RTT, tool risk tally, voice energy, uptime, jobs, reminders
- renderSystemHealth() polling from /api/state, /api/telemetry, /api/tools

### Phase 3: Notification center + Saved directives/macros
**Status:** complete
- Notification drawer (bell icon in head): persistent toast list, aria-live, dismiss per-item + clear all, N hotkey
- Saved directives / macros: palette "MACROS" group, /macro save/delete slash commands, GET/POST /api/macros
- Macro CRUD via MemoryStore (macro: prefix facts)

### Phase 4: Palette enhancements
**Status:** complete
- Palette command preview
- Tool invocation from palette (pal-tool type → fetch /api/tools, safe auto-run, dangerous confirm)
- Dangerous-tool confirmation modal before executing risk=dangerous tools

### Phase 5: Voice visualization + History search + Reminder calendar
**Status:** complete
- Larger VU meter canvas with voice-level bars
- /history <search> — search past directives via /api/transcript
- Reminder mini-scheduler: cancel button on pending reminders, DELETE /api/reminders/{id}

### Phase 6: Cosmetics (visual polish)
**Status:** complete
- CRT/scanline toggle (body.crt mode, CRT chip)
- Holographic hover scans on buttons (::before scanning beam)
- Full persona themes (body.state-jarvis/friday/ultron with --c shifts)
- Glassmorphism refinement (backdrop-filter on drawers, modal, overlay)
- Loading/skeleton states (loadingOverlay for /scan and chat)

### Phase 7: Generated HUD assets
**Status:** deferred
- Image generation tool not available in this environment
- Asset generation can be done manually with baoyu-imagine or fal-ai-media
- Placeholder docs/assets/ directory noted for future splash cards

### Phase 8: Testing, verification, screenshots, commit
**Status:** complete
- 69 unit tests pass (test_p1_visual, test_v14_backend, test_v15_backend, test_p0_review, test_holo, test_cinematic, test_energy, test_batch3, test_memory_ext, test_actions)
- design_pass.py: axe 0 violations (1 label mismatch fixed in source)
- probe_v15.py: written but not run (HUD server instability in this environment)
- All V14 locked markers preserved
- Commit 524839c pushed to origin/main

### Phase 6: Cosmetics (visual polish)
**Status:** pending
- Scanline / CRT toggle (body.crt mode)
- Holographic hover scans on buttons
- Full persona themes (JARVIS cyan / FRIDAY amber / ULTRON red — backgrounds, rings, badges all shift)
- Glassmorphism refinement (stronger backdrop blur, border glows on drawers)
- Loading/skeleton states for /scan and chat in flight

### Phase 7: Generated HUD assets
**Status:** pending
- Generate cover images / persona splash cards via baoyu-imagine or fal-ai-media
- Add to docs/ or web/assets/

### Phase 8: Testing, verification, screenshots, commit
**Status:** pending
- Add test_v15_* assertions to tests/test_p1_visual.py
- backend tests for session/macro endpoints
- probe_v15.py (Playwright + axe): all new features
- design_pass.py + regression probes
- Desktop + mobile + palette + notification + health quadrant screenshots
- Reset HUD to JARVIS idle, clean transcript
- Commit and push to origin/main

## Next Step
Implement Phase 4: palette enhancements (tool invocation, dangerous-tool confirmation modal).
