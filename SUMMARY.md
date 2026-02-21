# AI RAG Backend Summary

Production-ready Retrieval Augmented Generation (RAG) backend with asynchronous ingestion, hybrid retrieval, streaming answers, and MCP exposure, using self-hosted Ollama models.

For concrete endpoint examples and curl commands, see `API.md`.

## Overview

This system currently has three main runtime parts:

- **Ingestion**: Docling-based document parsing, hybrid chunking, metadata extraction, embeddings, and PostgreSQL persistence
- **Retrieval**: Hybrid (vector + BM25) retrieval, optional reranking, and answer generation/streaming via Ollama
- **MCP**: FastMCP server exposing `search_naue_knowledge` as a tool

Note: A separate evaluator/RAGAS module is not implemented in this repository at the moment.

## Architecture

```text
┌─────────────────────────────────────────────────────────────┐
│                   AI RAG Backend Architecture               │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌──────────────┐      ┌──────────────┐      ┌──────────┐  │
│  │  Ingestion   │──────▶   Storage    │◀─────│ Retrieval│  │
│  │   Module     │       │ (PostgreSQL)│      │  Module  │  │
│  └──────────────┘       └──────────────┘      └──────────┘  │
│         │                      │                             │
│         ▼                      ▼                             │
│  ┌──────────────┐      ┌──────────────┐                     │
│  │  Procrastinate│      │   FastMCP    │                     │
│  │ (job queue)   │      │ tool server  │                     │
│  └──────────────┘      └──────────────┘                     │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

## Ingestion Module

This module ingests local documents incrementally, enriches chunks with structured metadata, and stores vectors plus doc/index/kv records in PostgreSQL-backed LlamaIndex stores.

| Purpose                | Lib / Component                                | Role                                                                                               |
| ---------------------- | ---------------------------------------------- | -------------------------------------------------------------------------------------------------- |
| Document parsing / OCR | **Docling** (`DocumentConverter`)              | Parses PDF/Markdown content to structured document text                                            |
| Chunking               | **docling-core** `HybridChunker`               | Token-aware chunking (`CHUNK_SIZE_TOKENS`, default 350)                                            |
| Metadata extraction    | **PydanticAI** + **OllamaProvider**            | Strict LLM metadata extraction (language, keywords, doc type, author, department, confidentiality) |
| Language detection     | **langid**                                     | Detects `en`, `de`, `pl`                                                                           |
| Embeddings             | **Ollama** (`nomic-embed-text`)                | Local embedding generation (`EMBEDDING_DIMENSIONS` default 768)                                    |
| Storage                | **llama-index-storage-\*** + **PGVectorStore** | Postgres-backed vector/doc/index/kv stores                                                         |
| Task queue             | **Procrastinate**                              | PostgreSQL-backed ingestion job queue                                                              |

## Retrieval Module

This module retrieves context with hybrid search (when enabled), optionally reranks candidates, and generates final answers through Ollama models.

| Purpose               | Lib / Component                              | Role                                                |
| --------------------- | -------------------------------------------- | --------------------------------------------------- |
| Vector search         | **PGVectorStore** (PostgreSQL + pgvector)    | Similarity retrieval from vector table              |
| Hybrid search         | **BM25Retriever** + **QueryFusionRetriever** | BM25 + vector fusion (Reciprocal Rank) when enabled |
| Re-ranking            | **OllamaReranker**                           | Optional LLM rerank of retrieved candidates         |
| LLM answer generation | **Ollama AsyncClient**                       | Generates final answer and streaming tokens         |
| Streaming API         | FastAPI `/query/stream` (SSE)                | Streams `token` events and final `done` payload     |
| MCP server            | **FastMCP**                                  | Exposes `search_naue_knowledge` tool                |

## Tech Stack

The stack is optimized for self-hosted operation: local models via Ollama, PostgreSQL for vector and state persistence, and FastAPI/FastMCP for serving.

### Core Libraries

- **FastAPI** + **Uvicorn**
- **LlamaIndex** (vector store/index/docstore integration)
- **Docling** + **docling-core HybridChunker**
- **Ollama** (LLM + embeddings + optional reranking)
- **PostgreSQL + pgvector**
- **Procrastinate** (queue on PostgreSQL)
- **FastMCP**

### Runtime Services

These are the external services the backend expects to be available in development/production.

- **PostgreSQL** database
- **Ollama** service for local models
- Optional **Adminer** (from compose) for DB inspection

## Data Flow

The following pipelines show how documents move through ingestion and how user questions move through retrieval and generation.

### Ingestion Flow

```text
Folder (md/markdown/pdf)
    ↓
DocumentLoader
    ↓
Docling DocumentConverter
    ↓
HybridChunker (~350 tokens)
    ↓
PydanticAI metadata extraction + langid
    ↓
Signal filtering (min chars / alpha ratio)
    ↓
Ollama embeddings
    ↓
PGVectorStore + Postgres doc/index/kv stores
    ↓
State + job updates in PostgreSQL
```

### Retrieval Flow

```text
Query
    ↓
Vector retrieval (pgvector)
    + (optional) BM25 retrieval
    ↓
Reciprocal Rank fusion (if hybrid enabled)
    ↓
Optional rerank (OllamaReranker)
    ↓
Context build + citation mapping
    ↓
Ollama answer generation (sync or SSE stream)
```

## API Surface

The backend exposes ingestion, query, streaming, and health endpoints, plus one MCP tool endpoint surface.

### Core Endpoints

- `GET /health`
- `POST /query`
- `POST /query/stream` (SSE)
- `POST /ingest` (queue job)
- `GET /ingest/{job_id}`
- `GET /ingest`
- `POST /ingest/{job_id}/cancel`
- `POST /ingest/pdf`

### MCP Tool

- `search_naue_knowledge(question, top_k, file_names?, file_paths?, headings?)`

## Storage Layout (PostgreSQL)

Per configured table/collection (`PGVECTOR_TABLE_NAME`, default `rag_chunks`):

- **Vector table**: `rag_chunks` (pgvector embeddings + node payloads)
- **Docstore table**: `rag_chunks_docstore`
- **Index store table**: `rag_chunks_indexstore`
- **KV store table**: `rag_chunks_kvstore`
- **Ingestion state**: `ingestion_file_state`
- **Ingestion jobs**: `ingest_jobs`
- **Procrastinate tables**: `procrastinate_jobs`, etc.

## Configuration Highlights

The most important environment variables are model selection, retrieval behavior, chunking, and queue/storage limits.

### Model and Retrieval

- `OLLAMA_MODEL` (default `qwen2.5:3b`)
- `OLLAMA_EMBED_MODEL` (default `nomic-embed-text`)
- `EMBEDDING_DIMENSIONS` (default `768`)
- `RETRIEVAL_HYBRID_ENABLED` (default `true`)
- `RERANK_ENABLED` (default `true`)
- `RETRIEVAL_TOP_K` (default `3`)
- `MAX_CONTEXT_CHARS` (default `8000`)

### Queue and Ingestion

- `PROCRASTINATE_QUEUE_NAME` (default `ingestion`)
- `CHUNK_SIZE_TOKENS` (default `350`)
- `INGESTION_MAX_FILES_PER_JOB`
- `INGESTION_STATE_TABLE`

## Operational Notes

These notes summarize runtime behavior and safeguards that affect reliability and observability.

- Startup performs dependency checks (Postgres + Ollama embedding sanity check).
- Embedding dimension mismatch is detected at startup and fails fast.
- Ingestion is incremental (file-hash based): changed files reindexed, removed files deleted.
- Query responses return compacted sources (`chunk_text` replaced with snippet to reduce payload size).
