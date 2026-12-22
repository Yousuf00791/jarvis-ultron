# jarvis-ultron Dockerfile
# Multi-stage build for production deployment

FROM python:3.11-slim AS builder

WORKDIR /app

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY pyproject.toml ./
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir hatchling \
    && pip install --no-cache-dir -e .

# Runtime stage
FROM python:3.11-slim AS runtime

WORKDIR /app

# Install runtime dependencies (OpenSSL for TLS, ca-certificates for HTTPS)
RUN apt-get update && apt-get install -y --no-install-recommends \
    openssl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Copy installed packages from builder
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy application source
COPY src/ ./src/
COPY pyproject.toml ./

# Create non-root user for security
RUN groupadd -r jarvis && useradd -r -g jarvis -d /app -s /sbin/nologin jarvis \
    && chown -R jarvis:jarvis /app

USER jarvis

# Expose HUD port
EXPOSE 8765

# Environment variables with sensible defaults
ENV JARVIS_BRAIN=ollama
ENV JARVIS_DB=/app/data/live.db
ENV OLLAMA_BASE=http://host.docker.internal:11434
ENV OLLAMA_MODEL=qwen3.5:2b
ENV JARVIS_EMBED=hash
ENV JARVIS_ALLOW_ACTIONS=0

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/state', timeout=5)" || exit 1

# Default command: run HUD server
ENTRYPOINT ["jarvis-ultron", "--hud", "8765", "--db", "/app/data/live.db", "--brain", "ollama"]
