# ai-rag-backend

Minimal RAG project for document ingestion and direct querying (rudi-rag style).

## Quick start

> [!NOTE]
>
> You need `Python 3.11+`, `uv`, and `Docker` (with Docker Compose) installed before running this backend project.

1. First clone this repository and navigate into your project directory
2. `cp env-example .env` - copy the **.env** file
3. Start infrastructure: `docker compose up -d`
4. Set local model config in `.env`:
    - `LLM_BASE_URL="http://localhost:11434"`
    - `LLM_MODEL="qwen2.5:3b"` (or your model)
5. Install dependencies: `uv sync`
6. Ingest PDFs from `data/`: `uv run python scripts/ingest.py`
7. Start terminal chat: `uv run python scripts/chat.py`
