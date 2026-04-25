# AI RAG Backend

Python / FastAPI backend implementing a RAG (Retrieval-Augmented Generation) pipeline. Ingests PDFs into a searchable vector knowledge base and serves queries via REST API and an MCP server.

## Stack

- Python 3.11+, FastAPI 0.115, uvicorn
- Package manager: uv
- Vector DB: pgvector (PostgreSQL extension) — port **5433**
- Queue: Redis
- AI inference: AWS Bedrock
- LLM: `anthropic.claude-haiku-4-5-20251001-v1:0`
- Embeddings: `BAAI/bge-m3`
- Indexing: llama-index

---

## Onboarding

**Prerequisites:** Docker, Python 3.11+, `uv` (`pip install uv`), AWS credentials configured.

1. `cp env-example .env` and fill in all required values (see **Key environment variables** below)
2. `docker compose up -d` — starts PostgreSQL (5433), Redis, MCP server, worker
3. `uv sync` — install Python dependencies from lockfile
4. `uv run uvicorn app.main:app --reload` — start dev server on `localhost:8000`
5. Verify: `curl http://localhost:8000/health` should return `{"status": "ok"}`

**Ingest test documents:**
```bash
uv run python scripts/ingest.py  # place PDFs in the configured input path first
```

---

## Dev environment

Docker Compose starts all services (postgres, redis, mcp, worker):

```bash
docker compose up -d          # start postgres, redis, mcp, worker
uv sync                       # install dependencies from lockfile
uv run uvicorn app.main:app --reload  # start dev server (localhost:8000)
docker compose down           # stop all services
docker compose logs -f        # tail all service logs
docker compose logs -f worker # tail worker logs only
```

---

## Commands

```bash
uv sync                               # install dependencies from lockfile
uv run uvicorn app.main:app --reload  # start dev server (localhost:8000)
uv run python scripts/ingest.py       # ingest documents into vector DB
uv run python scripts/chat.py         # interactive CLI chat (testing)
uv run pytest                         # run test suite
uv run pytest -x -v                   # fail-fast with verbose output
uv run ruff check .                   # lint
uv run ruff format .                  # format
uv run mypy app/                      # type-check
```

---

## Project structure

```
app/
  main.py            # FastAPI app factory, middleware, lifespan
  routers/           # route handlers (one file per domain)
  schemas/           # Pydantic request/response models
  services/          # business logic (search, ingestion, auth)
  models/            # SQLAlchemy ORM models
  db.py              # database session and connection
  config.py          # pydantic-settings config (reads from .env)
scripts/
  ingest.py          # CLI: ingest PDFs into vector DB
  chat.py            # CLI: interactive test chat
tests/
  conftest.py        # fixtures (test DB, async client)
  test_*.py          # unit and integration tests
pyproject.toml       # dependencies, uv config, ruff, mypy settings
env-example          # env template (copy to .env)
docker-compose.yml   # PostgreSQL, Redis, MCP, worker services
```

---

## Architecture

```
PDF → ingest.py → llama-index chunker → BAAI/bge-m3 embeddings
                                      → pgvector (PostgreSQL :5433)

HTTP client → FastAPI (:8000) → search_knowledge()
                              → pgvector similarity query
                              → AWS Bedrock (Claude Haiku) → response

MCP client  → MCP server (:stdio) → search_knowledge tool
```

**Key design decisions:**
- Ingestion is async and Redis-queued — never call ingestion from API handlers directly
- Vector similarity search uses pgvector via SQLAlchemy ORM helpers (never raw SQL)
- MCP server exposes `search_knowledge` as a tool — its schema must stay stable
- Config is loaded via `pydantic-settings` from `.env` — never use `os.getenv()` in app code

---

## Key environment variables

```bash
DATABASE_URL=           # postgresql://user:pass@localhost:5433/dbname
REDIS_URL=              # redis://localhost:6379
AWS_ACCESS_KEY_ID=      # Bedrock auth
AWS_SECRET_ACCESS_KEY=  # Bedrock auth
AWS_REGION=             # e.g. us-east-1
```

Copy `env-example` to `.env` and fill in values.

---

## Testing

- Tests live in `tests/` with `pytest` + `pytest-asyncio`
- Use `conftest.py` fixtures for DB sessions and async HTTP client
- Integration tests run against a real test database — no mocking the DB
- Run before every PR: `uv run pytest`
- Type-check before every PR: `uv run mypy app/`

**What must be tested:**
- All route handlers (happy path + error cases)
- Search relevance (at least a smoke test with known documents)
- Ingestion pipeline (unit test chunker, embedding, storage steps)

---

## Deployment

**Production checklist:**
1. Set all env vars in the production environment (never reuse dev values)
2. `AWS_REGION` must match the Bedrock model region
3. `DATABASE_URL` uses the production pgvector instance
4. Run `docker compose up -d` for services; deploy the FastAPI app separately
5. After deploy: `curl https://<prod-host>/health` to verify

**MCP server note:** The MCP server runs as a subprocess inside the Docker container — it is not exposed on a port. `ai-rag-frontend` connects to it via `stdio` transport.

---

## Cross-project context

- **Consumed by:** `ai-rag-frontend` — connects via `RAG_API_BASE_URL` (defaults to `http://localhost:8000`)
- **MCP tool schema:** `search_knowledge` — changing its parameters breaks `ai-rag-frontend`
- **Port:** 8000 — does not conflict with `t3extend-typo3-api` (8010) or Next.js apps (3000)

---

## Notes

- **PostgreSQL runs on port 5433** (not default 5432) — always check `DATABASE_URL` on connection errors
- `env-example` (no dot prefix) is the template — copy to `.env`
- Redis is used for ingestion job queue only — no caching layer yet
- Changing the embedding model (`BAAI/bge-m3`) requires re-ingesting all documents

---

## Workflows

- Document ingestion to production: `@.ai/workflows/ingest-production.md`

---

## Rules

@.ai/rules/python-fastapi.md

---

## For Claude Code

### Slash commands

| Command | What it does |
|---------|---|
| `/ingest` | Run document ingestion pipeline |
| `/logs` | Tail Docker service logs |
| `/test` | Run the full test suite |

### Rules loaded automatically

| Rule file | Applied to |
|-----------|---|
| `.ai/rules/python-fastapi.md` | `**/*.py`, `pyproject.toml` |

### Constraints

- Do not call ingestion functions directly from API route handlers — use the Redis queue
- Do not change the `search_knowledge` MCP tool schema without updating `ai-rag-frontend`
- Always use `uv` — never `pip install` or `poetry`
- PostgreSQL is on port **5433**, not 5432
- AWS credentials come from environment — never hardcode them

### Permissions

See `.claude/settings.local.json` — `npm install *` and WebFetch from GitHub are pre-approved.
