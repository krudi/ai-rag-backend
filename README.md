# ai-rag-backend

A modular RAG pipeline designed to transform PDFs and structured data into a private, searchable knowledge base.

## Quick start

> [!NOTE]
>
> You need `Python 3.11+`, `uv`, and `Docker` (with Docker Compose) installed before running this backend project.

1. First clone this repository and navigate into your project directory
2. `cp env-example .env` - copy the **.env** file
3. Start infrastructure: `docker compose up -d`
4. Install dependencies: `uv sync`
5. Ingest PDFs from `data/`: `uv run python scripts/ingest.py`
6. Start terminal chat: `uv run python scripts/chat.py`

## Architecture

The local stack contains:

- `mcp`: MCP SSE server exposing the `search_knowledge` tool.
- `worker`: RQ worker for background ingestion jobs.
- `postgres`: pgvector-enabled PostgreSQL database for vector storage.
- `redis`: Redis instance used by the ingestion queue and retrieval support data.
- `redisinsight`: optional local Redis inspection UI, enabled through the monitoring compose profile.

## How it works

Documents are read from `INGEST_DATA_DIR`, parsed, split into chunks, embedded, and stored in Postgres with pgvector. Redis is used for the ingestion queue and retrieval support data.

When the frontend asks a question, it calls the backend MCP endpoint. The backend retrieves relevant document chunks, sends the retrieved context to the configured AWS Bedrock model, and returns an answer with source information when available.

The exposed MCP tool is:

```text
search_knowledge(query: str) -> str
```

Use this tool for questions that should be answered from the private knowledge base, such as contracts, invoices, financial data, personal records, or any indexed document content.

## Background ingestion

For larger PDF batches, enqueue ingestion jobs and process them with an RQ worker:

1. Start a local worker: `uv run python worker.py`
2. Enqueue PDFs from `INGEST_DATA_DIR`: `uv run python scripts/enqueue_ingest.py`

With Docker Compose, the `worker` service uses Postgres/Redis container endpoints from `.env`.

## Frontend integration

- MCP SSE endpoint: `http://localhost:8000/sse`
- MCP host/port are read from `HOST` and `PORT` env vars
- Frontend should point `RAG_API_BASE_URL` to `http://localhost:8000`
- Chat requests from frontend can call MCP `tools/call` with `search_knowledge`

The frontend should not connect directly to Bedrock, Postgres, or Redis. Those responsibilities stay in the backend. The frontend should handle the chat UI, call the backend MCP tool, and render the answer and sources returned by the backend.
