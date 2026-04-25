Run the full test and quality suite for ai-rag-backend:

1. Ensure Docker services are running: `docker compose ps`
2. Run tests: `uv run pytest -v`
3. Run type checking: `uv run mypy app/`
4. Run linter: `uv run ruff check .`
5. Report any failures with file:line references and a summary of what passed/failed
