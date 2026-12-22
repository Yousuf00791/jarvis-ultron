# V20: Production Hardening & Voice Integration (COMPLETE)
# V21: Production Security & Authentication (COMPLETE)
# V21 Phase 2: SSL/TLS & Production Deployment (CURRENT)

## V18–V20 (all complete - see git log)

## V21 Phase 1: API Key Authentication (COMPLETE - commit 7aba042)
- memory.py: API keys table, CRUD methods, validate_api_key()
- app.py: generate_api_key(), list_api_keys(), toggle_api_key(), delete_api_key(), validate_api_key()
- hud.py: _auth_required() middleware, GET/POST/PATCH/DELETE /api/auth/keys endpoints
- Backward compatible: auth only required when at least one API key exists

## V21 Phase 2: SSL/TLS & Production Deployment (COMPLETE)
- hud.py: SSL/TLS support in make_server() via ssl_cert/ssl_key parameters, wraps socket with ssl.SSLContext
- hud.py: Per-key rate limiting via _rate_limiter_key (separate from IP-based _rate_limiter_ip)
- cli.py: --ssl-cert and --ssl-key CLI arguments, passed to make_server()
- Dockerfile: Multi-stage Python 3.11-slim build, non-root user, healthcheck, environment vars
- docker-compose.yml: Container orchestration with volume mounts for data and certs
- jarvis-ultron.service: systemd service unit with security hardening (NoNewPrivileges, ProtectSystem, etc.)
- env.example: Example environment configuration file
- .dockerignore: Excludes git, Python cache, data, logs

## Verification
- All 71 unit tests pass
- API key CRUD verified: create, list, toggle (enable/disable), delete
- Auth enforcement verified: POST/DELETE/PATCH require valid key, GET/OPTIONS public
- Disabled keys cannot authenticate
- Bootstrap: POST /api/auth/keys always allowed (create first key)
- SSL/TLS: make_server() accepts ssl_cert/ssl_key, wraps socket with ssl.SSLContext
- Per-key rate limiting: separate _rate_limiter_key instance for authenticated requests
- HUD running on port 8765 with V21 Phase 2 code

## Files Changed (V21 Phase 2)
M src/jarvis_ultron/hud.py
M src/jarvis_ultron/cli.py
A Dockerfile
A docker-compose.yml
A jarvis-ultron.service
A env.example
A .dockerignore
M task_plan.md

## Next Step
V21 complete — ready for V22 planning (API key rate limiting per key, monitoring, or advanced deployment options)
