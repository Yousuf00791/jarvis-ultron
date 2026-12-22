# V18: Command Center Operations — Service Registry & Health Dashboard (COMPLETE)
# V19: Agent Detail View & Per-Agent Tool Approval (IN PROGRESS)

## V18 Phases (all complete)

### Phase 1: Service Registry Backend
**Status:** complete
- `src/jarvis_ultron/services.py` — ServiceRegistry with health polling, start/stop/restart/delete
- Service endpoints: GET /api/services, POST /api/services/{name}/{action}, DELETE /api/services/{name}
- Service health polling in `refreshServices()` + `paintServiceHealth()` in `hud.js`

### Phase 2: Service Dashboard UI
**Status:** complete
- Service health grid in health quadrant (SERVICES tile with live status dots)
- SERVICES group in command palette (Ctrl+K)
- Service restart/stop/start actions via serviceAction()
- CSS: .hq-service-grid, .hq-service, .hq-chip-dot ok/warn/alert states

### Phase 2A: Live Dashboard Widgets & Action Feedback
**Status:** complete
- `src/jarvis_ultron/dashboard.py` — DashboardStore with health aggregation
- GET /api/dashboard — full dashboard widget payload
- Dashboard grid: health donuts (CPU/MEM/DISK), services strip, jobs, reminders, recent activity, tool summary
- Toast notification system for all chip/button actions
- Orb reacts to system state: color shifts by service health, pulse/morph by CPU/mem
- All quick chips show toast feedback
- logEvent feeds dashboard recent-activity widget
- refreshDashboard polls every 5s

### Phase 2B: Per-Service Detail View
**Status:** complete
- GET /api/services/{name} — service detail with uptime, PID, error message
- POST /api/services toggle_enable / toggle_auto_restart
- app.py: get_service_detail(), _session_start tracked
- Service detail drawer (#serviceDrawer) with detail grid, toggle switches, action buttons
- CSS: .svc-drawer-content, .svc-detail-grid, .svc-toggle-switch, .svc-actions, .svc-output
- JS: openServiceDrawer(), closeServiceDrawer(), renderServiceDetail(), serviceToggle()
- Service chips open drawer instead of restart-only

### Phase 3: Agent Router / Multi-Agent Supervisor
**Status:** complete
- `src/jarvis_ultron/agents.py` — RouterAgent, ResearchAgent, CodeAgent, AutomationAgent, GeneralAgent, Orchestrator
- Router classifies intent (research/code/automation/general) with confidence
- app.py: _handle() uses orchestrator.orchestrate(); tracks _last_agent, _agent_confidences
- get_agent_roster(), get_last_agent() methods
- GET /api/agents — agent roster endpoint
- AGENTS group in command palette
- AGENT tile in side-instrument rail with color-coded agent names

## V19 Phase 1: Agent Detail View & Per-Agent Tool Approval (IN PROGRESS)

### Backend
- `src/jarvis_ultron/agents.py` — Added AgentResult.reasoning_trace, pending_tools, timestamp fields
- Orchestrator: _history per agent, _pending_tools per agent, add_pending_tool(), get_pending_tools(),
  approve_tool(), deny_tool(), get_agent_detail(), get_all_agent_history()
- app.py: get_agent_detail(), get_pending_tools(), approve_pending_tool(), deny_pending_tool() methods
- hud.py: GET /api/agents/{name}, GET /api/pending-tools, POST /api/pending-tools/{id}/approve, POST /api/pending-tools/{id}/deny

### Frontend
- Agent detail drawer (#agentDrawer) with header, confidence badge, recent history, pending tools
- CSS: .agt-drawer-content, .agt-history, .agt-pending, .agt-pending-item, .agt-pending-actions
- JS: openAgentDrawer(), closeAgentDrawer(), renderAgentDetail(), fetchAgentDetail(),
  approvePendingTool(), denyPendingTool(), loadPendingTools(), refreshPendingTools()
- AGENT items in command palette open agent drawer
- Agent tag in side-instrument shows pending tool count badge
- closeOverlays() includes closeAgentDrawer()

### Testing
- All 71 unit tests pass
- Agent detail endpoint verified: /api/agents/code returns history, confidence, pending tools
- Pending tools endpoint verified: /api/pending-tools returns pending approvals
- Agent drawer opens/closes correctly
- Approve/deny pending tools via API

## Next Step
V19 Phase 1 complete — ready for V19 Phase 2 (workflow chaining: agent A output → agent B input)
or V19 Phase 3 (real brain integration with Ollama/OpenRouter)
