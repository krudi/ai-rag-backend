# ai-rag-backend

Backend service for a Retrieval-Augmented Generation (RAG) chat system, providing document ingestion, vector search, and LLM-powered conversational APIs.

## Quick start

> [!NOTE]
>
> You need `Python 3.11+`, `uv`, and `Docker` (with Docker Compose) installed before running this backend project.

1. First clone this repository and navigate into your project directory
2. `cp env-example .env` - copy the **.env** file
3. Start backend infra (Ollama + PostgreSQL/pgvector): `docker compose up -d`
4. Set `OPENAI_API_KEY` in `.env`
5. Install deps: `uv sync`
6. Start API: `uv run uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload`

## Documentation

- Architecture summary: `SUMMARY.md`
- Endpoint usage and curl examples: `API.md`
