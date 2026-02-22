# API Guide

This file contains practical API usage for ingestion, querying, health, reset, and local quality checks.

All protected endpoints require `Authorization: Bearer <BETTER_AUTH_JWT>`.
You can retrieve this token from your frontend Better Auth server via `GET /api/auth/token`.

## Ingest knowledge files

Store `.md`, `.markdown`, and `.pdf` files in `data/documents/`, then ingest:

```bash
curl -X POST http://localhost:8000/ingest \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <BETTER_AUTH_JWT>" \
  -d '{"folder_path":"./data/documents"}'
```

`/ingest` runs in background and returns a `job_id`. Check progress:

```bash
curl http://localhost:8000/ingest/<job_id> \
  -H "Authorization: Bearer <BETTER_AUTH_JWT>"
```

List recent jobs:

```bash
curl http://localhost:8000/ingest \
  -H "Authorization: Bearer <BETTER_AUTH_JWT>"
```

If you submit the same `folder_path` while a job is already queued/running, the API reuses the existing job and returns `reused_existing_job=true`.

Cancel a running job:

```bash
curl -X POST http://localhost:8000/ingest/<job_id>/cancel \
  -H "Authorization: Bearer <BETTER_AUTH_JWT>"
```

Ingestion is incremental:

- new/changed files are re-embedded
- unchanged files are skipped
- removed files are deleted from PostgreSQL pgvector table
- file-hash state is persisted in PostgreSQL table `ingestion_file_state` (per collection)

Ingest a single PDF (base64 payload):

```bash
curl -X POST http://localhost:8000/ingest/pdf \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <BETTER_AUTH_JWT>" \
  -d '{"file_name":"manual.pdf","file_content_base64":"<BASE64_BYTES>"}'
```

PDF ingestion uses Docling for extraction and Markdown conversion before chunking.

## Query API

Use these endpoints for synchronous and streaming QA over the indexed corpus, with optional filters and explicit stateless chat history.

```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <BETTER_AUTH_JWT>" \
  -d '{"question":"How old is Patryk?","top_k":5,"filters":{"file_names":["notes.md"]}}'
```

With explicit chat history:

```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <BETTER_AUTH_JWT>" \
  -d '{"question":"And what is his role?","chat_history":[{"role":"user","content":"How old is Patryk?"},{"role":"assistant","content":"Patryk is 26 years old."}]}'
```

With chat history passed explicitly (OpenAI-style stateless requests):

```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <BETTER_AUTH_JWT>" \
  -d '{"question":"Follow-up message","chat_history":[{"role":"user","content":"First message"},{"role":"assistant","content":"First answer"}]}'
```

Streaming query (SSE):

```bash
curl -N -X POST http://localhost:8000/query/stream \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <BETTER_AUTH_JWT>" \
  -d '{"question":"Stream this answer","chat_history":[{"role":"user","content":"Earlier question"},{"role":"assistant","content":"Earlier answer"}]}'
```

Retrieval uses hybrid search:

- vector retrieval + BM25 retrieval
- reciprocal-rank fusion
- Ollama-based reranking

## Health check

This endpoint is used for liveness checks and quick verification that the API process is reachable.

```bash
curl http://localhost:8000/health
```

## Reset all ingested data

Use this script in development to clear indexed vectors, ingestion state, and related job records before a clean re-ingest.

CLI:

```bash
uv run python scripts/reset_ingest.py
```

This also clears PostgreSQL-backed incremental ingestion state and ingestion job state.

## Lint and types

Run these commands before commits/PRs to keep formatting, static typing, and test coverage checks consistent.

```bash
uv run ruff check src tests scripts
uv run ruff format src tests scripts
uv run mypy src scripts
uv run pytest -q
```

Install Ruff as a project-local dev dependency (not global):

```bash
uv add --dev ruff
```
