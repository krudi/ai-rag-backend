---
description: Python FastAPI + uv conventions for this project
globs: ["**/*.py", "pyproject.toml"]
alwaysApply: false
---

# Python / FastAPI Conventions

## Package manager

Always use `uv` — never `pip` or `poetry` directly.

```bash
uv sync                  # install all dependencies from lockfile
uv add <package>         # add a dependency
uv add --dev <package>   # add a dev dependency
uv run <script>          # run a script in the project env
```

## FastAPI patterns

- Async route handlers with full type hints
- Pydantic models for all request/response schemas — never use plain dicts
- Dependency injection via `Depends()` for DB sessions, auth, config
- Router-per-domain: `routers/users.py`, `routers/items.py`, etc.

## Typing

- Full type annotations on all function signatures
- Use `pydantic-settings` for config — never `os.getenv()` directly

## Error handling

- Raise `HTTPException` at the router layer
- Business logic raises domain exceptions; routers catch and convert

## Commands

```bash
uv sync                               # install deps
uv run uvicorn app.main:app --reload  # dev server
uv run python scripts/ingest.py       # ingest documents
uv run python scripts/chat.py         # CLI test chat
```

## Project-specific

- Vector search uses pgvector via SQLAlchemy — use ORM helpers, never raw SQL for similarity queries
- Ingestion is async and queued via Redis — don't call ingestion functions directly in API handlers
- MCP server exposes `search_knowledge` tool — keep its schema stable, ai-rag-frontend depends on it
