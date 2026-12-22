# V18: Command Center Operations — Service Registry & Health Dashboard

## Goal
Transform the HUD from a command line into a true command center by adding a live service registry with health polling, interactive health dashboard widgets, per-service detail views, and service control from the palette/head tools.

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

### Phase 2A: Live Dashboard Widgets & Action Feedback
**Status:** complete
- Create `src/jarvis_ultron/dashboard.py` — DashboardStore with health aggregation,
  service/job/reminder/tool counts, recent activity feed, cached payload
- GET /api/dashboard — full dashboard widget payload
- Dashboard HTML grid: health donuts (CPU/MEM/DISK), services strip, jobs list,
  reminders list, recent activity feed, tool risk summary
- Toast notification system for all chip/button actions
- Orb reacts to system state: color shifts (green/amber/red) by service health,
  pulse/morph by CPU/memory load
- All quick chips show toast feedback on click
- logEvent feeds dashboard recent-activity widget
- refreshDashboard polls every 5s, integrated into updateTelemetry loop

### Phase 2B: Per-Service Detail View
**Status:** complete
- GET /api/services/{name} — single service detail endpoint with uptime, PID, error message
- POST /api/services toggle_enable / toggle_auto_restart actions
- app.py: get_service_detail() method, _session_start tracked
- Service detail drawer HTML (#serviceDrawer) with header, detail grid, toggle switches, action buttons
- CSS: .svc-drawer-content, .svc-detail-grid, .svc-toggle-switch, .svc-actions, .svc-output
- JS: openServiceDrawer(), closeServiceDrawer(), renderServiceDetail(), fetchServiceDetail(),
  serviceToggle(), formatUptime(), service chips open drawer instead of restart-only
- Dashboard service list items open drawer on click
- Escape closes drawer; closeOverlays() includes closeServiceDrawer()

### Phase 3: Testing & Verification
**Status:** complete
- All 71 unit tests pass
- Service endpoints verified: GET /api/services/{name} detail, POST toggle_enable/toggle_auto_restart
- Dashboard endpoint verified: GET /api/dashboard returns live health, services, jobs, reminders, tools, recent events
- HUD running on port 8765 with V18 Phase 2B code

## Next Step
V18 Phase 2B complete — ready for Phase 3 (agent router / multi-agent supervisor) or Phase 2C (mobile dashboard)
