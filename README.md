# ai-rag-backend

Minimal RAG backend with MCP SSE transport for knowledge-base chat and document ingestion.

## Quick start

> [!NOTE]
>
> You need `Python 3.11+`, `uv`, and `Docker` (with Docker Compose) installed before running this backend project.

1. First clone this repository and navigate into your project directory
2. `cp env-example .env` - copy the **.env** file
3. Start infrastructure: `docker compose up -d`
4. Set Bedrock model config in `.env`:
    - `BEDROCK_API_KEY="<your-aws-bearer-token>"` if you use bearer auth
    - `AWS_REGION="eu-central-1"` or your Bedrock region
    - `LLM_MODEL="openai.gpt-oss-20b-1:0"` or your Bedrock model
5. Install dependencies: `uv sync`
6. Ingest PDFs from `data/`: `uv run python scripts/ingest.py`
7. Start terminal chat: `uv run python scripts/chat.py`

## Background ingestion

For larger PDF batches, enqueue ingestion jobs and process them with an RQ worker:

1. Start Redis/Postgres: `docker compose up -d redis postgres`
2. Enqueue PDFs from `INGEST_DATA_DIR`: `uv run python scripts/enqueue_ingest.py`
3. Start a local worker: `uv run python worker.py`

With Docker Compose, the `worker` service uses Postgres/Redis container endpoints from `.env`.

## Frontend integration

- MCP SSE endpoint: `http://localhost:8000/sse`
- MCP host/port are read from `HOST` and `PORT` env vars
- Frontend should point `RAG_API_BASE_URL` to `http://localhost:8000`
- Chat requests from frontend can call MCP `tools/call` with `search_knowledge`
