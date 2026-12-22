# V18: Command Center Operations — Service Registry & Health Dashboard

## Goal
Transform the HUD from a command line into a true command center by adding a live service registry with health polling, interactive health dashboard widgets, and service control from the palette/head tools.

## Phases

### Phase 1: Service Registry Backend
**Status:** complete
- Create `src/jarvis_ultron/services.py` — ServiceRegistry class with health polling, start/stop/restart/delete
- Add service endpoints to `app.py` (GET /api/services, POST /api/services/{name}/{action})
- Add service endpoints to `hud.py` (GET /api/services, POST /api/services, DELETE /api/services/{name})
- Add service health polling to `refreshServices()` + `paintServiceHealth()` in `hud.js`

### Phase 2: Service Dashboard UI
**Status:** complete
- Add service health grid to health quadrant (SERVICES tile with live status dots)
- Add SERVICES group to command palette (Ctrl+K)
- Add service restart/stop/start actions via serviceAction() from palette/tiles
- CSS: .hq-service-grid, .hq-service, .hq-chip-dot ok/warn/alert states
- Add service status chips to head-tools or quick-chips
- Add service list to palette (SERVICES group)
- Add service restart/stop/start actions from palette
- Add service health gauges to health quadrant or new dashboard panel

### Phase 3: Testing & Verification
**Status:** complete
- All 71 unit tests pass
- Service endpoints verified: GET /api/services, POST /api/services (start/stop/restart/poll/delete), DELETE /api/services/{name}
- HUD running on port 8765 with V18 code

## Next Step
Create services.py ServiceRegistry class
