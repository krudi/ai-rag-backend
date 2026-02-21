# ai-rag-backend

Backend service for a Retrieval-Augmented Generation (RAG) chat system, providing document ingestion, vector search, and LLM-powered conversational APIs.

## Quick start

> [!NOTE]
>
> You need `Python 3.11+`, `uv`, and `Docker` (with Docker Compose) installed before running this backend project.

1. First clone this repository and navigate into your project directory
2. `cp env-example .env` - copy the **.env** file
3. Start backend infra (Ollama + PostgreSQL/pgvector): `docker compose up -d`
    - keep `compose.yaml` (this is the active Compose file used by Docker Compose)
4. Pull Ollama models (once):
    1. `docker exec -it ai-rag-backend-ollama ollama pull qwen2.5:3b`
    2. `docker exec -it ai-rag-backend-ollama ollama pull nomic-embed-text`
5. `uv sync`: sync dependencies with `uv` (creates `.venv` automatically):
6. `uv run uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload` - to start the backend
7. `uv run procrastinate --app=src.ingestion.procrastinate_app:ingestion_app worker` - to process queued ingestion jobs
8. `uv run fastmcp run src/mcp/server.py:mcp --transport http --host 0.0.0.0 --port 8001` - to expose MCP tool `search_naue_knowledge`

## Documentation

Use the documents below depending on what you need: high-level architecture, or concrete endpoint usage.

- Architecture and stack summary: `SUMMARY.md`
- Full API usage and curl examples: `API.md`

For day-to-day API calls (`/ingest`, `/query`, `/query/stream`, `/health`), use the examples in `API.md`.
