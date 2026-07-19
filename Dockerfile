# Stage 1: Builder
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS builder

WORKDIR /build

# Copy lock files first for better layer caching
COPY pyproject.toml uv.lock ./

# Install dependencies with uv (--no-dev to exclude test dependencies)
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

# Copy application code
COPY app/ ./app/


# Stage 2: Runtime
FROM python:3.12-slim-bookworm

# Create non-root user
RUN useradd -m -u 1000 appuser

WORKDIR /app

# Copy virtual environment from builder
COPY --from=builder --chown=appuser:appuser /build/.venv ./.venv
COPY --from=builder --chown=appuser:appuser /build/app ./app

# Set PATH to use the venv
ENV PATH="/app/.venv/bin:$PATH"

USER appuser

EXPOSE 8000

# Healthcheck using Python's urllib instead of curl
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/healthz', timeout=5); print('healthy')" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
