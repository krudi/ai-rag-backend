FROM python:3.12-slim

WORKDIR /app

ENV PATH="/app/.venv/bin:$PATH"

LABEL org.opencontainers.image.title="ai-rag-backend" \
    org.opencontainers.image.description="A modular RAG pipeline designed to transform PDFs and structured data into a private, searchable knowledge base." \
    org.opencontainers.image.source="https://github.com/krudi/ai-rag-backend" \
    org.opencontainers.image.licenses="MIT"

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Install the native OpenCV runtime libraries used by Docling and a fully local
# Tesseract OCR engine with the languages used by the document collection.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libxcb1 \
        libgl1 \
        libglib2.0-0 \
        tesseract-ocr \
        tesseract-ocr-deu \
        tesseract-ocr-eng \
        tesseract-ocr-pol \
    && rm -rf /var/lib/apt/lists/*

# Create the runtime user before dependency installation so the virtual
# environment remains writable for `uv run` development and diagnostic commands.
RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && chown appuser:appuser /app

# Copy dependency files first for layer caching
COPY --chown=appuser:appuser pyproject.toml uv.lock ./

# Install runtime dependencies only
USER appuser
RUN uv sync --frozen --no-dev --no-install-project

# Copy source
COPY --chown=appuser:appuser . .

EXPOSE 8000

CMD ["python", "-m", "src.entrypoints.server"]
