# AI RAG Backend Summary

Minimal RAG backend with JWT-protected API and a simple core based on:

- `src/ingestion/config.py`
- `src/ingestion/pipeline.py`
- `src/query/engine.py`

## Runtime Components

- **API**: FastAPI (`src/main.py`, `src/api/*`)
- **Auth**: Bearer JWT verification (`src/security.py`)
- **Ingestion**: Docling + OpenAI embeddings + PGVector + Redis docstore
- **Query**: Hybrid retrieval (vector + BM25), LLM rerank, OpenAI answer generation

## External Dependencies

- PostgreSQL with `pgvector`
- Redis
- OpenAI API key

## Data Flow

1. `POST /ingest` or `POST /ingest/pdf` loads PDF documents.
2. Documents are parsed/chunked in `src/ingestion/pipeline.py`.
3. Chunks are embedded and stored in PostgreSQL pgvector.
4. Chunks are mirrored into Redis docstore for BM25 retrieval.
5. `POST /query` or `POST /query/stream` uses `src/query/engine.py` to retrieve and answer.

## API Endpoints

- `GET /health`
- `POST /ingest`
- `POST /ingest/pdf`
- `POST /query`
- `POST /query/stream`

All non-health endpoints require:

- `Authorization: Bearer <BETTER_AUTH_JWT>`
