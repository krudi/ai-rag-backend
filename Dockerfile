FROM python:3.11-slim

WORKDIR /app

ENV PATH="/app/.venv/bin:$PATH"

LABEL org.opencontainers.image.title="ai-rag-backend" \
    org.opencontainers.image.description="Backend service for a Retrieval-Augmented Generation (RAG) chat system, providing document ingestion, vector search, and LLM-powered conversational APIs." \
    org.opencontainers.image.source="https://github.com/krudi/ai-rag-backend" \
    org.opencontainers.image.licenses="MIT"

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Copy dependency files first for layer caching
COPY pyproject.toml uv.lock ./

# Install runtime dependencies only
RUN uv sync --frozen --no-dev --no-install-project

# Create unprivileged user once; avoid expensive recursive chown later.
RUN useradd --create-home --shell /usr/sbin/nologin appuser

# Copy source
COPY --chown=appuser:appuser . .

EXPOSE 8000
USER appuser

CMD ["python", "mcp_server.py"]
