# AI RAG Backend

Backend service for a private retrieval-augmented generation system. The project ingests local documents, indexes them for hybrid retrieval, and exposes a Model Context Protocol (MCP) tool that a frontend can call to answer questions with document context.

The backend owns document ingestion, retrieval, Bedrock model access, vector storage, Redis-backed retrieval state, and source attribution. The frontend should remain a client of this service and should not need direct access to Bedrock credentials or database connections.

## Architecture

```text
ai-rag-frontend
  -> MCP SSE endpoint
  -> search_knowledge tool
  -> hybrid retrieval
  -> AWS Bedrock
  -> answer with sources
```

The local stack contains:

- `mcp`: MCP SSE server exposing the `search_knowledge` tool.
- `worker`: RQ worker for background ingestion jobs.
- `postgres`: pgvector-enabled PostgreSQL database for vector storage.
- `redis`: Redis instance used by the ingestion queue and retrieval support data.
- `redisinsight`: optional local Redis inspection UI, enabled through the monitoring compose profile.

## How It Works

Documents are placed in `INGEST_DATA_DIR`, usually `./data` for local development. The ingestion pipeline parses supported documents, chunks their text, creates embeddings, and persists the index into the configured pgvector table.

At query time, the MCP server builds a retrieval engine, searches the indexed content, sends the retrieved context to the configured Bedrock model, and returns the answer together with source filenames where available.

The exposed MCP tool is:

```text
search_knowledge(query: str) -> str
```

Use this tool for questions that must be grounded in the private document collection, such as contracts, invoices, financial information, personal records, or any content stored in the indexed documents.

## Backend And Frontend Responsibilities

The frontend should call the backend MCP endpoint and render the returned answer and sources. It should not implement retrieval logic, hold Bedrock credentials, connect to Postgres, or read Redis directly.

The backend is responsible for:

- parsing and chunking documents
- creating embeddings
- storing and querying vectors
- managing Redis-backed ingestion jobs
- calling AWS Bedrock
- returning grounded answers with source metadata

The frontend is responsible for:

- chat UI and user interaction
- connecting to the backend MCP endpoint
- calling `search_knowledge`
- rendering answers and source references

For local development, the frontend should point to:

```env
RAG_API_BASE_URL=http://localhost:8000
```

The MCP SSE endpoint is available at:

```text
http://localhost:8000/sse
```

## Requirements

- Python 3.11+
- uv
- Docker with Docker Compose
- AWS credentials or runtime role with access to the configured Bedrock model

## Configuration

Create a local environment file:

```bash
cp env-example .env
```

Important settings:

```env
HOST=0.0.0.0
PORT=8000
CORS_ORIGINS=http://localhost:3000

AWS_REGION=eu-central-1
BEDROCK_API_KEY=
LLM_MODEL=openai.gpt-oss-20b-1:0

EMBED_MODEL=BAAI/bge-m3
EMBEDDING_DIMENSIONS=1024

DATABASE_URL=postgresql://postgres:postgres@localhost:5433/rag
PGVECTOR_TABLE_NAME=documents

REDIS_HOST=localhost
REDIS_PORT=6379
REDIS_DB=0
REDIS_NAMESPACE=rag

INGEST_DATA_DIR=./data
INGEST_QUEUE_NAME=ingestion
INGEST_JOB_TIMEOUT_SECONDS=1800
INGEST_RESULT_TTL_SECONDS=3600
INGEST_FAILURE_TTL_SECONDS=86400
INGEST_RETRY_MAX=3
```

When running through Docker Compose, the `mcp` and `worker` services override selected hostnames so containers can reach `postgres` and `redis` on the internal Docker network.

## Local Development

Install dependencies:

```bash
uv sync
```

Start local infrastructure:

```bash
docker compose up -d postgres redis
```

Start the MCP server locally:

```bash
uv run python mcp_server.py
```

Run the terminal chat helper:

```bash
uv run python scripts/chat.py
```

## Ingestion

Run ingestion immediately in the current process:

```bash
uv run python scripts/ingest.py
```

For background ingestion, start a worker:

```bash
uv run python worker.py
```

Then enqueue an ingestion job:

```bash
uv run python scripts/enqueue_ingest.py
```

Use direct ingestion for small local updates. Use the queue flow for larger batches or when the backend should keep serving requests while ingestion runs separately.

## Docker Compose

Start the full local stack:

```bash
docker compose up -d
```

Start only the core runtime services:

```bash
COMPOSE_PROFILES=core docker compose up -d
```

Start with RedisInsight:

```bash
COMPOSE_PROFILES=core,monitoring docker compose up -d
```

Compose is intended for local development and self-contained testing. For hosted deployment, use the `Dockerfile` to build the backend image and provide production Postgres, Redis, and AWS credentials through the target platform.

## Deployment Notes

The `Dockerfile` builds the backend runtime image and starts `mcp_server.py` by default. In production, run at least one MCP service instance and one worker process if background ingestion is required.

Recommended production dependencies:

- managed PostgreSQL with pgvector support
- managed Redis
- AWS IAM role or credentials with Bedrock access
- persistent object storage or mounted volume for documents, depending on the ingestion workflow

Do not commit `.env`, local PDFs, generated data, caches, or virtual environments.

## Quality Checks

Run static checks before committing:

```bash
uv run ruff check .
uv run mypy .
```

The repository currently does not include an automated test suite.

## Repository Layout

```text
mcp_server.py              MCP SSE server and search_knowledge tool
worker.py                  RQ worker entrypoint
scripts/ingest.py          direct ingestion command
scripts/enqueue_ingest.py  background ingestion enqueue command
scripts/chat.py            local chat helper
src/config.py              application settings
src/ingestion/             ingestion pipeline, queue, and tasks
src/query/                 retrieval and Bedrock query engine
compose.yaml               local infrastructure and runtime services
Dockerfile                 deployable backend image
env-example                environment variable template
```
