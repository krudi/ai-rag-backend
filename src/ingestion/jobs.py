"""PostgreSQL + Procrastinate-backed background ingestion jobs."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from psycopg.errors import DuplicateObject

from src.config import get_settings
from src.ingestion.job_store import (
    StoredJob,
    cancel_job,
    ensure_jobs_table,
    find_active_job,
    get_job,
    insert_job,
    list_jobs,
)
from src.ingestion.procrastinate_app import ingestion_app, process_ingest_job
from src.models.schemas import IngestJobStatusResponse
from src.utils.errors import ExternalServiceError

JobStatus = Literal["queued", "running", "completed", "failed"]
logger = logging.getLogger(__name__)


@dataclass(slots=True)
class IngestJobState:
    job_id: str
    folder_path: str
    collection_name: str
    status: JobStatus = "queued"
    progress_message: str = "Queued"
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())


class IngestionJobManager:
    """Manage long-running ingestion tasks."""

    def __init__(self, max_history: int = 100) -> None:
        self._max_history = max(10, max_history)
        self._started = False

    async def start(self) -> None:
        """Initialize queue dependencies and schema."""

        settings = get_settings()
        try:
            await ingestion_app.open_async()
            try:
                await ingestion_app.schema_manager.apply_schema_async()
            except Exception as exc:
                cause = exc.__cause__
                if isinstance(cause, DuplicateObject):
                    logger.warning(
                        "Procrastinate schema already exists or partially exists; "
                        "continuing startup: %s",
                        cause,
                    )
                else:
                    raise
            await ensure_jobs_table(settings)
        except Exception as exc:
            raise ExternalServiceError(
                service="postgres",
                operation="ingestion_queue_start",
                message="Failed to initialize Procrastinate ingestion queue",
            ) from exc
        self._started = True

    async def stop(self) -> None:
        """Close queue connection."""

        if not self._started:
            return
        await ingestion_app.close_async()
        self._started = False

    async def submit(self, folder_path: str, collection_name: str) -> tuple[IngestJobState, bool]:
        settings = get_settings()
        normalized_folder = folder_path.strip()
        normalized_collection = collection_name.strip()
        try:
            existing = await find_active_job(settings, normalized_folder, normalized_collection)
            if existing:
                return self._state_from_stored(existing), True

            state = await insert_job(
                settings,
                job_id=str(uuid4()),
                folder_path=normalized_folder,
                collection_name=normalized_collection,
            )
            await process_ingest_job.defer_async(
                job_id=state.job_id,
                folder_path=normalized_folder,
                collection_name=normalized_collection,
            )
            return self._state_from_stored(state), False
        except Exception as exc:
            raise ExternalServiceError(
                service="postgres",
                operation="enqueue_ingest_job",
                message="Failed to enqueue ingestion job",
            ) from exc

    async def to_response(self, job_id: str) -> IngestJobStatusResponse | None:
        settings = get_settings()
        state = await get_job(settings, job_id)
        if state is None:
            return None
        return self._stored_to_response(state)

    async def list_responses(self, limit: int = 50) -> list[IngestJobStatusResponse]:
        """Return latest jobs for UI polling/debug."""

        settings = get_settings()
        states = await list_jobs(settings, limit=max(1, min(limit, self._max_history)))
        return [self._stored_to_response(state) for state in states]

    async def cancel(self, job_id: str) -> bool:
        """Cancel queued/running job."""

        settings = get_settings()
        return await cancel_job(settings, job_id)

    @staticmethod
    def _state_from_stored(state: StoredJob) -> IngestJobState:
        return IngestJobState(
            job_id=state.job_id,
            folder_path=state.folder_path,
            collection_name=state.collection_name,
            status=state.status,  # type: ignore[arg-type]
            progress_message=state.progress_message,
            created_at=state.created_at,
        )

    @staticmethod
    def _stored_to_response(state: StoredJob) -> IngestJobStatusResponse:
        return IngestJobStatusResponse(
            job_id=state.job_id,
            status=state.status,  # type: ignore[arg-type]
            progress_message=state.progress_message,
            created_at=state.created_at,
            collection_name=state.collection_name,
            result=state.result,
            error=state.error,
        )
