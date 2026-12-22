# V16: Command Center Operations — Refinement, Polish & Missing Features

## Goal
V15 added 18 major features but shipped a broad surface area with some rough edges and missing planned items (reminder calendar mini-scheduler, session save/load UI, keyboard customizer, history search UI, macro quick-chips, auto-save, sound design, visual refinements). V16 tightens everything: polish the V15 surface, ship the remaining planned features, add procedural sound + motion craft, and harden accessibility across the expanded UI.

## Phases

### Phase 1: V15 Surface Polish & Bug Triage
**Status:** complete
- Fix mobile overlap: health quadrant (left:38px) + quick-chips (centered) collide on ~390px screens
- Verify axe 0 still holds across all V15 additions (notification drawer, macros, tool confirm modal, loading overlay)
- Ensure all V14 locked markers still intact
- Reduce-motion / MOTION pause coverage for new V15 animations

### Phase 2: Remaining Planned Features
**Status:** complete
- Reminder mini-scheduler: view pending by due time, reschedule, cancel from memory drawer
- Session save/load UI: dropdown in head or palette to restore named sessions
- Keyboard customizer: remap M/T/L/V/N hotkeys from KEYS legend
- Macro quick-chips: one-tap run of saved macros from quick-chips row
- Auto-save session on interval / before close

### Phase 3: Sound Design & Motion Craft
**Status:** complete
- Procedural UI sounds (click, toggle, palette open/close, notification, error, success) via Web Audio API (no new deps)
- Sound on/off toggle integration with existing MUTE chip
- Subtle entrance/exit motions for drawers, palette, notification toast
- Sound design respects reduced-motion / MOTION pause

### Phase 4: Visual Polish (Cosmetics)
**Status:** complete
- Stronger glassmorphism (border glows, inner sheen on drawers)
- Persona-specific ambient tints beyond --c (background wash, badge colors, ring tints)
- Skeleton/loading states for macros, tools, health data
- Empty states with illustration-style SVG for notification center, macros, health

### Phase 5: Testing & Verification
**Status:** in_progress
- Add test_v16_* assertions to tests/test_p1_visual.py
- Backend tests for scheduler, session UI, keyboard customizer
- probe_v16.py: all new V15+V16 features + axe 0
- design_pass.py + regression probes (v15, v14, v13, v12, v11, v10)
- Desktop + mobile + palette + notification + health + scheduler screenshots
- Reset HUD to JARVIS idle, clean transcript

### Phase 6: Commit & Push
**Status:** pending
- Commit all V16 changes and push to origin/main

## Next Step
Review V15 shipped surface, then lock V16 scope and begin Phase 1.
