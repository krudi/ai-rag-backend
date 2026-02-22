# API Guide

All protected endpoints require:

- `Authorization: Bearer <BETTER_AUTH_JWT>`

## Health

```bash
curl http://localhost:8000/health
```

## Ingest folder (PDF files)

`POST /ingest` ingests all `.pdf` files from the provided folder path.

```bash
curl -X POST http://localhost:8000/ingest \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <BETTER_AUTH_JWT>" \
  -d '{"folder_path":"./data/documents"}'
```

## Ingest single PDF

`POST /ingest/pdf` ingests one PDF file sent as base64.

```bash
curl -X POST http://localhost:8000/ingest/pdf \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <BETTER_AUTH_JWT>" \
  -d '{"file_name":"manual.pdf","file_content_base64":"<BASE64_BYTES>"}'
```

## Query

```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <BETTER_AUTH_JWT>" \
  -d '{"question":"What does the manual say?","top_k":5}'
```

With chat history:

```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <BETTER_AUTH_JWT>" \
  -d '{"question":"And what is the next step?","chat_history":[{"role":"user","content":"What does the manual say?"},{"role":"assistant","content":"..."}]}'
```

## Streaming query (SSE)

```bash
curl -N -X POST http://localhost:8000/query/stream \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <BETTER_AUTH_JWT>" \
  -d '{"question":"Stream the answer","top_k":5}'
```

Events:

- `event: token` with `{ "delta": "..." }`
- `event: done` with final payload (`answer`, `sources`, `collection_name`)
