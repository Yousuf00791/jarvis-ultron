# V17 Findings

## Context
Building on V16 (commit a582260) which added: reminder reschedule, session save/load, keyboard customizer, macro quick-chips, auto-save, procedural sound, glassmorphism, persona ambience.
70 unit tests pass. design_pass.py: axe 0 across all views.

## V16 Shipped Surface (to preserve)
- Backend: /api/session/save|load, /api/macros, /api/keybinds, /api/session/save (auto), /api/reminders/{id} DELETE+PATCH, /api/reminders/complete
- Frontend: quick-chips, health-quadrant, notifyDrawer, palette (commands/personas/recent/macros/tools/sessions), /macro, /history, /remind, reminder cancel/reschedule, CRT toggle, VU meter, loading overlay, persona themes, keybind list
- Locked markers V6–V16 all intact

## V17 Scope (all four options)

### Option A: AI/Brain Integration Depth
- Ollama model list endpoint (GET /api/models) + model switching (POST /api/models/switch)
- Conversation memory window: summarize older turns / pin facts UI
- Embedding provider toggle: hash ↔ ollama (POST /api/embed/set)
- Tool approval UI: approve/deny pending calls from palette

### Option B: Plugin/Extension System
- Plugin registry UI: list/enable/disable plugins (GET/POST /api/plugins)
- Custom slash commands from HUD (POST /api/commands/custom)
- Webhook output config (POST /api/webhooks)

### Option C: Mobile-First Refinement
- Touch-optimized palette (larger hit targets, swipe to dismiss)
- PWA manifest (manifest.json) + service worker (offline command queue)
- Haptic feedback (vibration API) on palette/tap interactions

### Option D: Observability/Ops
- Job scheduler UI (view/edit scheduled jobs from /api/jobs)
- Audit log export (GET /api/audit/export download)
- Health dashboard sparkline history (CPU/mem/disk trends over time)

## Open Questions
- Plugin sandboxing: are plugins stubs or real Python modules?
- Webhook auth: shared secret or none?
- PWA scope: entire HUD or just command queue?
