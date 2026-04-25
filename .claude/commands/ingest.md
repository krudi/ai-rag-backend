Run the document ingestion pipeline:

1. Check that Docker services are running: `docker compose ps`
2. If postgres or redis are not running: `docker compose up -d`
3. Run the ingestion script: `uv run python scripts/ingest.py`
4. Monitor output for errors and report how many documents were processed
5. If any documents failed, show the error details
