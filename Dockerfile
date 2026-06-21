# =============================================================================
# Dockerfile - Funding Arbitrage Signals Bot
# =============================================================================
# Multi-stage build with pre-flight checks
# =============================================================================

# =============================================================================
# STAGE 1: Builder - Install dependencies
# =============================================================================
FROM python:3.11-slim AS builder

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create working directory
WORKDIR /app

# Copy dependency files first (for better caching)
COPY pyproject.toml poetry.lock ./

# Install Poetry
RUN pip install --no-cache-dir poetry==1.8.3

# Install Python dependencies
RUN poetry config virtualenvs.in-project false
RUN poetry config virtualenvs.create false
RUN poetry install --no-interaction --no-ansi --no-root

# =============================================================================
# STAGE 2: Final - Application runtime
# =============================================================================
FROM python:3.11-slim AS final

# Set labels
LABEL maintainer="Funding Arbitrage Team"
LABEL org.opencontainers.image.title="Funding Arbitrage Signals Bot"
LABEL org.opencontainers.image.description="Async funding-rate arbitrage signal generator"
LABEL org.opencontainers.image.version="1.2.0-MVP"

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_HOME=/app \
    PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH="/app"

# Install runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# Create non-root user for security
RUN groupadd -r arbitrage && useradd -r -g arbitrage -d /app -s /sbin/nologin arbitrage

# Create directories with proper permissions
RUN mkdir -p /app/data/signals /app/config /app/logs && \
    chown -R arbitrage:arbitrage /app

WORKDIR /app

# Copy Python environment from builder
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin
COPY --from=builder /usr/local/lib/python3.11 /usr/local/lib/python3.11

# Copy application code
COPY --chown=arbitrage:arbitrage . .

# Copy example config if real config doesn't exist
RUN if [ ! -f /app/config/exchanges.yaml ]; then \
        cp /app/config/exchanges.yaml.example /app/config/exchanges.yaml 2>/dev/null || true; \
    fi

# Set permissions
RUN chown -R arbitrage:arbitrage /app && \
    chmod +x /app/scripts/*.py

# Switch to non-root user
USER arbitrage

# Expose UI port
EXPOSE 8080

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import sys; sys.exit(0 if __import__('os').path.exists('/app/main.py') else 1)" || exit 1

# =============================================================================
# Default command - run UI mode
# =============================================================================
ENTRYPOINT ["/bin/bash", "-c"]
CMD ["python main.py"]