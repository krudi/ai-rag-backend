# ai-rag-backend

A modular RAG pipeline designed to transform PDFs and structured data into a private, searchable knowledge base.

## Quick start

> [!NOTE]
>
> You need `Python 3.11+`, `uv`, and `Docker` (with Docker Compose) installed before running this backend project.

1. First clone this repository and navigate into your project directory
2. `cp env-example .env` - copy the **.env** file
3. Generate `RAG_API_KEY` with `openssl rand -hex 32` and copy the same value to the frontend `.env`
4. Start infrastructure and the local Ollama model server: `docker compose up -d`
5. Download the chat model once: `docker compose exec ollama ollama pull qwen3.5:9b`
6. Install dependencies: `uv sync`
7. Add PDFs to `data/`, for example `data/pdfs/example.pdf`
8. Copy the workspace's organization ID from the frontend administration page
9. Ingest PDFs from `data/`: `uv run python scripts/ingest.py --organization-id <organization-id>`
10. Start terminal chat: `uv run python scripts/chat.py --organization-id <organization-id>`

## Architecture

The local stack contains:

- `mcp`: authenticated MCP server exposing the `search_knowledge` tool over streamable HTTP, with legacy SSE
  compatibility.
- `worker`: RQ worker for background ingestion jobs.
- `postgres`: pgvector-enabled PostgreSQL database for vector storage.
- `adminer`: browser-based PostgreSQL viewer at `http://localhost:8084`.
- `redis`: Redis instance used by the ingestion queue and retrieval support data.
- `redisinsight`: optional local Redis inspection UI, enabled through the monitoring compose profile.
- `ollama`: private OpenAI-compatible model server at `http://localhost:11434`, consumed by the frontend.

## How it works

Documents are read from `INGEST_DATA_DIR`, parsed with high-quality PDF OCR, split into chunks, embedded, and stored in
Postgres with pgvector. Every Better Auth organization receives a separate hashed pgvector table and Redis docstore
namespace, and every node also carries an organization metadata filter.

When the frontend asks a question, it validates the user's active organization and calls the backend MCP endpoint with a
server-only service key and `X-Organization-ID`. The backend returns evidence exclusively from that organization's
stores, and the frontend sends that context to its configured OpenAI-compatible model provider to generate the answer.

The exposed MCP tool is:

```text
search_knowledge(query: str) -> str
```

Use this tool for questions that should be answered from the private knowledge base, such as contracts, invoices, financial data, personal records, or any indexed document content.

## Ingestion

Run a normal ingest when you want to add or update PDFs without clearing the existing knowledge base:

```bash
uv run python scripts/ingest.py --organization-id <organization-id>

# Docker equivalent
docker compose run --rm worker python scripts/ingest.py --organization-id <organization-id>
```

Normal ingestion is non-destructive. If you removed PDFs from `data/`, their old chunks can remain in Postgres/Redis until you explicitly reset the stores.

Data created before organization isolation remains in the legacy unscoped table and is intentionally not queried. Ingest
it once with the correct `--organization-id` to place it in that organization's isolated stores.

For a clean rebuild from the current `data/` folder, reset the stores first and then ingest again:

```bash
uv run python scripts/reset_stores.py --organization-id <organization-id>
uv run python scripts/ingest.py --organization-id <organization-id>
```

The reset command clears the configured pgvector table and matching Redis docstore namespace. Restart the MCP server after a reset/reingest so it rebuilds its cached query engine:

```bash
docker compose restart mcp
```

## Background ingestion

For larger PDF batches, enqueue ingestion jobs and process them with an RQ worker:

1. Start a local worker: `uv run python -m src.entrypoints.worker`
2. Enqueue PDFs from `INGEST_DATA_DIR`:
   `uv run python scripts/enqueue_ingest.py --organization-id <organization-id>`

With Docker Compose, the `worker` service uses Postgres/Redis container endpoints from `.env`.

## Frontend integration

- MCP streamable HTTP endpoint: `http://localhost:8000/mcp`
- Legacy MCP SSE endpoint: `http://localhost:8000/sse`
- MCP host/port are read from `APP_HOST` and `APP_PORT` env vars
- Frontend should set `RAG_MCP_URL` to `http://localhost:8000/mcp`
- Frontend and backend must use the same strong `RAG_API_KEY`; send it as `Authorization: Bearer <key>`
- Every private request must include the server-validated active organization as `X-Organization-ID`
- Chat requests from frontend can call MCP `tools/call` with `search_knowledge`

`/health` and `/ready` remain public for container probes. MCP and legacy SSE requests fail closed when the service key
is missing, return `401` for an invalid bearer token, and return `400` without a valid organization header. The key and
organization header belong only in server-to-server requests—never in browser code.

The frontend should not connect directly to Postgres or Redis. It owns model-provider access and the chat UI; the backend owns document ingestion, retrieval, and source evidence.

## Database viewer

Open Adminer at `http://localhost:8084` and use server `postgres`, the database/user values from `.env`, and the configured PostgreSQL password.
