# RAG Pipeline Roadmap

This document summarizes the current backend state and a practical step-by-step plan to evolve it into a strong production RAG pipeline.

## 1. Current State Assessment

Short answer: this is a good minimal base, but not yet production-grade.

What is already good:
- JWT-protected FastAPI API (`/ingest`, `/ingest/pdf`, `/query`, `/query/stream`, `/health`)
- Ingestion with Docling + chunking + embeddings + PGVector + Redis docstore
- Hybrid retrieval (vector + BM25) + rerank
- Provider switch (`RAG_PROVIDER=openai|ollama`)

Main gaps before calling it "very good":
- No ingestion idempotency/versioning (re-ingest strategy is basic)
- No robust fallback when BM25/docstore is empty
- No evaluation harness (retrieval quality, answer faithfulness)
- No retrieval/latency metrics or tracing for bottlenecks
- Limited resilience controls (timeouts, backoff policy tuning, circuit breaking)

## 2. Dependency Audit (requirements.txt)

Used by current code:
- `fastapi`
- `uvicorn[standard]`
- `pydantic`
- `pydantic-settings`
- `llama-index`
- `llama-index-vector-stores-postgres`
- `llama-index-storage-docstore-redis`
- `llama-index-retrievers-bm25`
- `llama-index-readers-docling`
- `llama-index-node-parser-docling`
- `llama-index-llms-openai`
- `llama-index-llms-ollama`
- `llama-index-embeddings-openai`
- `llama-index-embeddings-ollama`
- `psycopg2-binary`
- `docling`
- `docling-core[chunking-openai]`
- `sqlalchemy`
- `PyJWT[crypto]`

Likely removable from `requirements.txt` (not used in current code path):
- `llama-index-storage-docstore-postgres`
- `llama-index-storage-index-store-postgres`
- `llama-index-storage-kvstore-postgres`
- `procrastinate`
- `langid`
- `pydantic-ai`

Notes:
- `python-dotenv` is optional because `pydantic-settings` can load `.env` directly; keep if you use it elsewhere.
- `pyproject.toml` is already cleaner than `requirements.txt`. Prefer keeping one source of truth.

## 3. Step-by-Step Improvement Plan

## Phase 0: Stabilize Current Behavior
1. Add explicit fallback to vector-only retrieval when BM25 has zero docs.
2. Return structured error codes for ingest/query failures (dimension mismatch, empty corpus, provider auth).
3. Add startup validation endpoint checks for:
   - Postgres reachability
   - Redis reachability
   - Provider reachability (OpenAI/Ollama)

Definition of done:
- No `502` from empty BM25; query returns deterministic fallback behavior.

## Phase 1: Ingestion Robustness
1. Add file-level dedup/versioning via content hash.
2. Add partial-failure handling (continue other files if one file fails).
3. Add optional OCR config profile for heavy PDFs.
4. Store ingestion run metadata (file count, chunk count, duration, errors).

Definition of done:
- Re-ingesting same folder is fast and stable.

## Phase 2: Retrieval Quality
1. Add metadata filters as first-class query options (doc type/year/source).
2. Tune chunking profile by document type (tax docs vs notes vs manuals).
3. Add rerank guards:
   - max candidates
   - fallback if reranker fails
4. Add source confidence thresholding.

Definition of done:
- Better source precision and lower empty-response rate.

## Phase 3: LLM Answer Quality and Safety
1. Strengthen prompt template:
   - explicit citation policy
   - unknown handling ("I don’t know")
2. Add answer post-check:
   - require citation for factual claims
   - block response if no supporting chunks
3. Add configurable answer length/style modes.

Definition of done:
- Higher faithfulness and fewer unsupported statements.

## Phase 4: Observability and SLOs
1. Add metrics:
   - ingest duration
   - embedding latency
   - retrieval latency
   - generation latency
   - token usage (where available)
2. Add request-level trace IDs across ingest/query pipeline.
3. Add baseline SLO targets (P95 query latency, error rate).

Definition of done:
- You can explain failures and regressions with data.

## Phase 5: Evaluation Harness
1. Build a small golden dataset (question -> expected sources/answer hints).
2. Add offline evaluation job:
   - retrieval hit@k
   - faithfulness/groundedness score
3. Add regression gate in CI for quality metrics.

Definition of done:
- Model/chunking/retrieval changes are measurable before deploy.

## Phase 6: Data and Security Hardening
1. Add document-level ACL metadata (per user/org/tenant scope).
2. Enforce ACL filtering in retrieval before rerank/answer.
3. Add PII controls (redaction strategy where needed).

Definition of done:
- Access boundaries are enforced at retrieval level.

## Phase 7: Cost and Throughput Optimization
1. Add embedding cache by content hash.
2. Add adaptive batch sizing per provider.
3. Add optional background worker path for heavy ingestion jobs.

Definition of done:
- Lower ingest cost and predictable throughput under load.

## 4. Recommended Next 3 Tasks (high impact)

1. Implement BM25-empty fallback to vector-only retrieval.
2. Add ingestion run metadata table and idempotent file hashing.
3. Add evaluation script with 20-50 benchmark questions from your own PDFs.

## 5. Reference Docs

Primary docs used for planning:
- LlamaIndex BM25 Retriever: https://docs.llamaindex.ai/en/latest/api_reference/retrievers/bm25/
- LlamaIndex QueryFusionRetriever: https://docs.llamaindex.ai/en/stable/api_reference/retrievers/query_fusion/
- LlamaIndex PGVectorStore: https://docs.llamaindex.ai/en/stable/api_reference/storage/vector_store/postgres/
- Docling pipeline options: https://docling-project.github.io/docling/reference/pipeline_options/

Note: If you want a strict Context7-based version, provide Context7 access in this environment and this plan can be remapped 1:1 to those docs.
