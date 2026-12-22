# V17: Command Center Operations — AI, Plugins, Mobile & Observability

## Goal
Complete V17 across all four directions:
- **A: AI/Brain Integration Depth** — Ollama model switching, conversation memory window, embedding provider toggle, tool approval workflow UI
- **B: Plugin/Extension System** — plugin registry UI, custom slash commands, webhook outputs
- **C: Mobile-First Refinement** — touch-optimized palette, PWA manifest + service worker, haptic feedback
- **D: Observability/Ops** — job scheduler UI, audit log export, health dashboard sparkline history

## Phases

### Phase 1: Plan & Review Current Code
**Status:** complete
- Review current hud.py, memory.py, app.py, router.py, actions.py structure
- Identify insertion points for each V17 feature
- Confirm test infrastructure

### Phase 2: Option A — AI/Brain Integration Depth
**Status:** pending
- Ollama model list endpoint + model switching from palette
- Conversation memory window controls (summarize/pin)
- Embedding provider toggle (hash ↔ ollama)
- Tool approval workflow UI (approve/deny pending calls from palette)

### Phase 3: Option B — Plugin/Extension System
**Status:** pending
- Plugin registry: list/enable/disable plugins
- Custom slash commands defined from HUD
- Webhook output configuration

### Phase 4: Option C — Mobile-First Refinement
**Status:** pending
- Touch-optimized palette (larger hit targets, swipe gestures)
- PWA manifest + service worker for offline command queuing
- Haptic feedback integration

### Phase 5: Option D — Observability/Ops
**Status:** pending
- Job scheduler UI (view/edit scheduled jobs)
- Audit log export (full session trail download)
- Health dashboard sparkline history (CPU/mem/disk trends)

### Phase 6: Testing, Verification, Commit
**Status:** pending
- Add test_v17_* assertions
- Run design_pass.py (axe 0) + regression probes
- Desktop + mobile screenshots
- Reset HUD to JARVIS idle, commit and push

## Next Step
Add frontend JS/CSS for all V17 features (palette groups, mobile touch, PWA, haptic, job scheduler UI, audit export, health sparkline).
