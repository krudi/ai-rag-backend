# AI RAG Backend

FastAPI RAG pipeline — PDF ingestion, vector search via pgvector, AWS Bedrock inference, MCP server.

@AGENTS.md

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
