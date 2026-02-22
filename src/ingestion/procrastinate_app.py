"""Procrastinate app and ingestion queue task."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import procrastinate

from src.clients import OllamaEmbedder, PostgresVectorStore
from src.config import Settings, get_settings
from src.ingestion.job_store import (
    mark_job_completed,
    mark_job_failed,
    mark_job_running,
    update_job_progress,
)
from src.ingestion.service import IngestionService

logger = logging.getLogger(__name__)
_background_tasks: set[asyncio.Task[Any]] = set()

settings = get_settings()
ingestion_app = procrastinate.App(
    connector=procrastinate.PsycopgConnector(conninfo=settings.postgres_dsn)
)


def _build_service(task_settings: Settings) -> IngestionService:
    embedder = OllamaEmbedder(
        base_url=task_settings.ollama_base_url,
        model=task_settings.ollama_embed_model,
        batch_size=task_settings.embedding_batch_size,
    )
    vector_store = PostgresVectorStore(
        host=task_settings.postgres_host,
        port=task_settings.postgres_port,
        database=task_settings.postgres_db,
        user=task_settings.postgres_user,
        password=task_settings.postgres_password,
        schema_name=task_settings.postgres_schema,
        table_name=task_settings.collection_name,
        embed_dim=task_settings.embedding_dimensions,
        embed_model=embedder.model_client,
    )
    return IngestionService(settings=task_settings, vector_store=vector_store)


@ingestion_app.task(name="ingestion.process_folder")
async def process_ingest_job(job_id: str, folder_path: str, collection_name: str) -> None:
    """Execute folder ingestion for queued job id."""

    run_settings = get_settings()
    was_claimed = await mark_job_running(run_settings, job_id)
    if not was_claimed:
        return

    service = _build_service(run_settings)
    try:
        def _on_progress(message: str) -> None:
            task = asyncio.create_task(update_job_progress(run_settings, job_id, message))
            _background_tasks.add(task)
            task.add_done_callback(_background_tasks.discard)

        result = await service.ingest_folder(
            folder_path,
            progress=_on_progress,
            collection_name=collection_name,
        )
        was_completed = await mark_job_completed(run_settings, job_id, result)
        if not was_completed:
            logger.warning("Skipped completion update for non-running job: job_id=%s", job_id)
    except Exception as exc:
        logger.exception("Ingestion job failed: job_id=%s", job_id)
        was_failed = await mark_job_failed(run_settings, job_id, str(exc))
        if not was_failed:
            logger.warning("Skipped failure update for non-running job: job_id=%s", job_id)
        raise
    finally:
        await service.vector_store.close()
