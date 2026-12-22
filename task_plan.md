# V20: Production Hardening & Voice Integration (COMPLETE)

## V18 Phases (all complete)
- Phase 1: Service Registry — health polling, lifecycle management
- Phase 2: Service Dashboard UI — health grid, palette group, restart actions
- Phase 2A: Live Dashboard Widgets — health donuts, services strip, jobs, reminders, recent activity, tool summary, toast notifications, orb as master gauge
- Phase 2B: Per-Service Detail View — detail drawer, toggle enable/auto-restart, uptime/PID tracking
- Phase 3: Agent Router — multi-agent supervisor (Router/Research/Code/Automation/General)

## V19 Phases (all complete)
- Phase 1: Agent Detail View & Per-Agent Tool Approval — detail drawer, confidence scores, approve/deny pending tools
- Phase 2: Workflow Chaining — WorkflowEngine, default workflows (research_code_automate, research_code, code_automate), workflow drawer, execution trace
- Phase 3: Real Brain Integration & Agent-to-Agent Delegation — OllamaBrain with SSE streaming, health check, model availability, retry with backoff; DelegationContext, delegate_to() with chain tracking, cross-agent context

## V20 Phases (COMPLETE)

### Track A: Production Hardening
- **Rate Limiting**: Token-bucket per client IP (60 req/min, burst 10) via `RateLimiter` class in hud.py
- **Request Body Size Limit**: 64KB max via `_MAX_BODY_BYTES`, returns 413
- **CORS Support**: `do_OPTIONS()` handler with `Access-Control-Allow-Origin: *`, `Access-Control-Allow-Methods`, `Access-Control-Allow-Headers`
- **CORS Headers on all responses**: `_json()` includes CORS headers
- **Rate limiting on all HTTP methods**: GET, POST, DELETE, PATCH all checked

### Track B: Voice Integration
- **STT Endpoint**: `POST /api/stt` — accepts raw audio bytes (WebM/Opus), returns transcribed text via FasterWhisperSTT
- **Streaming Chat**: `POST /api/chat/stream` — SSE `text/event-stream` with real-time token delivery, fallback to non-streaming
- **Browser Voice UI**: `listenOnceBrowser()` in hud.js — MediaRecorder captures mic audio, sends to /api/stt → /api/chat → /api/tts, plays TTS audio via Web Audio API
- **MIC Button**: Falls back to browser voice, then backend voice loop; works in HUD-only mode (no --listen flag)

## Verification
- All 71 unit tests pass
- CORS preflight: 204 with correct headers
- Rate limiting: blocks requests exceeding 60/min per IP
- Body size limit: 413 for requests > 64KB
- All V20 endpoints verified: /api/brain/health, /api/brain/models, /api/dashboard, /api/services, /api/agents, /api/workflows, /api/workflows/history, /api/pending-tools, /api/stt, /api/chat/stream
- Ollama online: model_available=true (qwen3.5:2b)
- HUD running on port 8765 with V20 code

## Files Changed
M src/jarvis_ultron/hud.py
M src/jarvis_ultron/app.py
M src/jarvis_ultron/brain.py
M src/jarvis_ultron/agents.py
M src/jarvis_ultron/static/app.css
M src/jarvis_ultron/static/hud.js
M web/hud.js
M web/input.css

## Next Step
V20 complete — ready for V21 planning (API key auth, SSL/TLS, production deployment, monitoring)
