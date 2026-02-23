# ai-rag-backend

Backend service for a Retrieval-Augmented Generation (RAG) chat system, providing document ingestion, vector search, and LLM-powered conversational APIs.

## Quick start

> [!NOTE]
>
> You need `Python 3.11+`, `uv`, and `Docker` (with Docker Compose) installed before running this backend project.

1. First clone this repository and navigate into your project directory
2. `cp env-example .env` - copy the **.env** file
3. Start backend infra:
   - Core only (PostgreSQL/pgvector + Redis): `docker compose up -d`
   - With optional profile services:
     - `COMPOSE_PROFILES="core"` -> `ollama`
     - `COMPOSE_PROFILES="monitoring"` -> `adminer`, `redisinsight`
     - `COMPOSE_PROFILES="core,monitoring"` -> all optional services
4. Set your LLM endpoint in `.env` (OpenAI-compatible API):
   - remote OpenAI: set `OPENAI_API_KEY` and optional `OPENAI_BASE_URL`
   - local server (e.g. Ollama): set `OPENAI_BASE_URL="http://localhost:11434/v1"` and any non-empty `OPENAI_API_KEY`
5. Install deps: `uv sync`
6. Start API: `uv run uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload`

## Scripts

- Ingest all PDFs from `data/` and then wipe ingest completely:
  - `uv run python scrippts/ingest_all_then_wipe.py`
- Ingest from a custom folder without wipe:
  - `uv run python scrippts/ingest_all_then_wipe.py ./data --no-wipe`

- Chat in terminal (direct mode, no JWT/HTTP):
  - `uv run python scripts/chat_bot.py`
  - Optional: `uv run python scripts/chat_bot.py --top-k 3`

## Documentation

- Architecture summary: `SUMMARY.md`
- Endpoint usage and curl examples: `API.md`
