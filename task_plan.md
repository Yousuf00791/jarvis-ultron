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

### Phase 2A: Live Dashboard Widgets & Action Feedback (NEW)
**Status:** complete
- Create `src/jarvis_ultron/dashboard.py` — DashboardStore with health aggregation,
  service/job/reminder/tool counts, recent activity feed, cached payload
- GET /api/dashboard — returns full dashboard widget payload
- Dashboard HTML grid: health donuts (CPU/MEM/DISK), services strip, jobs list,
  reminders list, recent activity feed, tool risk summary
- Toast notification system for all chip/button actions
- Orb reacts to system state: color shifts (green/amber/red) by service health,
  pulse/morph by CPU/memory load
- All quick chips (STATUS, SCAN, CLEAR, PERSONA, MUTE, MOTION, CRT, PALETTE, AUDIT)
  show toast feedback on click
- logEvent feeds dashboard recent-activity widget
- refreshDashboard polls every 5s, integrated into updateTelemetry loop

### Phase 3: Testing & Verification
**Status:** complete
- All 71 unit tests pass
- Dashboard endpoint verified: GET /api/dashboard returns live health, services,
  jobs, reminders, tools, recent events
- HUD running on port 8765 with V18 Phase 2A code

## Next Step
V18 Phase 2A complete — ready for Phase 2B (per-service detail view) or Phase 3 (agent router)
