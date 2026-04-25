# Document Ingestion — Production

Ingest new PDF documents into the production vector database.

## Prerequisites

- SSH access to the production host
- Production `DATABASE_URL` and `AWS_*` credentials available
- Documents uploaded to the production input path

## Step 1 — Verify services

```bash
docker compose ps   # confirm postgres and redis are running
```

## Step 2 — Run ingestion

```bash
uv run python scripts/ingest.py
```

Monitor output for:
- Number of documents processed
- Chunking stats
- Embedding generation progress
- Any errors (document parse failures, embedding API errors)

## Step 3 — Verify in vector DB

```bash
# Connect to production postgres and count vectors
psql "$DATABASE_URL" -c "SELECT COUNT(*) FROM embeddings;"
```

Compare the count before and after — it should increase by the number of chunks generated.

## Step 4 — Smoke test

```bash
uv run python scripts/chat.py
```

Ask a question that should be answered by the newly ingested documents.
Verify the response cites the correct source.

## Notes

- Ingestion is idempotent for documents with the same source hash — re-running will not duplicate
- Large PDFs (>100 pages) may take several minutes due to embedding batching
- If AWS Bedrock rate-limits, the worker will retry automatically via Redis queue
- Check `docker compose logs -f worker` for real-time progress during large ingestion jobs
