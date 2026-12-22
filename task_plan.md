# V20: Production Hardening & Voice Integration (COMPLETE)
# V21: Production Security & Authentication (IN PROGRESS)

## V20 Phases (all complete)
- Track A: Production Hardening — rate limiting (60 req/min/IP), body size limit (64KB), CORS headers
- Track B: Voice Integration — STT endpoint, streaming chat (SSE), browser voice UI (MediaRecorder)

## V21 Phase 1: API Key Authentication (CURRENT - COMPLETE)
- memory.py: API keys table (key_hash, name, created_at, last_used_at, active), add_api_key(), list_api_keys(), get_api_key_by_hash(), toggle_api_key(), delete_api_key(), validate_api_key()
- app.py: generate_api_key(), list_api_keys(), toggle_api_key(), delete_api_key(), validate_api_key() methods
- hud.py: _auth_required() middleware (exempts GET/OPTIONS/key creation), GET /api/auth/keys, POST /api/auth/keys, PATCH /api/auth/keys/{id}, DELETE /api/auth/keys/{id}
- Backward compatible: auth only required when at least one API key exists

## V21 Phase 2: SSL/TLS & Production Deployment (PLANNED)
- TLS/HTTPS support with self-signed or Let's Encrypt certificates
- Dockerfile for containerized deployment
- systemd service unit for production hosting
- Rate limiting per API key (not just per IP)

## V21 Phase 3: Advanced Monitoring & Alerting (PLANNED)
- Prometheus metrics endpoint (/api/metrics)
- Health check endpoint with dependency status
- Request latency and error rate tracking

## Verification
- All 71 unit tests pass
- API key CRUD verified: create, list, toggle (enable/disable), delete
- Auth enforcement verified: POST/DELETE/PATCH require valid key, GET/OPTIONS are public
- Disabled keys cannot authenticate
- Key deletion removes access
- Backward compatible: no keys = no auth required

## Files Changed (V21 Phase 1)
M src/jarvis_ultron/memory.py
M src/jarvis_ultron/app.py
M src/jarvis_ultron/hud.py

## Next Step
V21 Phase 1 complete — ready for V21 Phase 2 (SSL/TLS, Docker, systemd) or V22 planning
