"""Health and readiness endpoints."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal, cast

from fastapi import APIRouter
from psycopg import AsyncConnection
from psycopg.rows import dict_row

from src.config import Settings, get_settings
from src.dependencies import get_embedder
from src.models.schemas import (
    AppStatus,
    ConfigSnapshot,
    DependenciesStatus,
    HealthDetailsResponse,
    HealthResponse,
    IngestJobsByStatus,
    LastIngestJob,
    OllamaStatus,
    PostgresStatus,
    QueueStatus,
    StatusStats,
)
from src.utils.sql import safe_identifier

router = APIRouter()
logger = logging.getLogger(__name__)

DependencyState = Literal["ok", "warn", "error"]
OverallState = Literal["ok", "degraded", "error"]
IngestJobState = Literal["queued", "running", "completed", "failed"]


@dataclass(slots=True, frozen=True)
class QueueSnapshot:
    jobs_table_exists: bool
    workers_table_exists: bool
    pending_jobs: int
    worker_count: int
    heartbeat: str | None


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Simple liveness endpoint."""

    return HealthResponse()


@router.get("/health/details", response_model=HealthDetailsResponse)
async def health_details() -> HealthDetailsResponse:
    """Detailed liveness/readiness endpoint for status dashboards."""

    settings = get_settings()
    now_utc = datetime.now(UTC).isoformat()

    postgres_dependency = await _postgres_dependency_status(settings)
    ollama_dependency = await _ollama_dependency_status(settings)
    queue_dependency = await _queue_dependency_status(settings)
    stats, last_job = await _stats_and_last_job(settings)

    dependency_states: set[DependencyState] = {
        postgres_dependency.status,
        ollama_dependency.status,
        queue_dependency.status,
    }
    overall_status = _overall_status(dependency_states)

    return HealthDetailsResponse(
        status=overall_status,
        timestamp_utc=now_utc,
        app=AppStatus(
            name=settings.app_name,
            version=settings.app_version,
            env=settings.app_env,
        ),
        dependencies=DependenciesStatus(
            postgres=postgres_dependency,
            ollama=ollama_dependency,
            queue=queue_dependency,
        ),
        stats=stats,
        config=ConfigSnapshot(
            retrieval_top_k=settings.retrieval_top_k,
            retrieval_hybrid_enabled=settings.retrieval_hybrid_enabled,
            retrieval_bm25_top_k=settings.retrieval_bm25_top_k,
            rerank_enabled=settings.rerank_enabled,
            rerank_top_n=settings.rerank_top_n,
            max_context_chars=settings.max_context_chars,
        ),
        last_ingest_job=last_job,
    )

async def _table_exists(conn: AsyncConnection[Any], qualified_name: str) -> bool:
    async with conn.cursor() as cur:
        await cur.execute("SELECT to_regclass(%s)", (qualified_name,))
        row = await cur.fetchone()
    if not row:
        return False
    if isinstance(row, dict):
        # Handles dict_row cursors used by stats queries.
        return bool(next(iter(row.values()), None))
    return bool(row[0])


def _overall_status(states: set[DependencyState]) -> OverallState:
    if "error" in states:
        return "error"
    if "warn" in states:
        return "degraded"
    return "ok"


async def _resolve_vector_table(
    conn: AsyncConnection[Any], schema: str, configured_table: str
) -> str:
    """Resolve physical pgvector table name.

    LlamaIndex PGVectorStore commonly materializes as `data_<table_name>`.
    Prefer the configured table if it exists, then try `data_<configured_table>`.
    """

    direct = configured_table
    if await _table_exists(conn, f"{schema}.{direct}"):
        return direct

    prefixed = f"data_{configured_table}"
    if await _table_exists(conn, f"{schema}.{prefixed}"):
        return prefixed

    return direct


async def _column_exists(conn: AsyncConnection[Any], schema: str, table: str, column: str) -> bool:
    async with conn.cursor() as cur:
        await cur.execute(
            """
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = %s AND table_name = %s AND column_name = %s
            LIMIT 1
            """,
            (schema, table, column),
        )
        row = await cur.fetchone()
    return bool(row)


async def _postgres_dependency_status(settings: Settings) -> PostgresStatus:
    configured_table = safe_identifier(settings.collection_name)
    schema = safe_identifier(settings.postgres_schema)
    display_table = configured_table
    try:
        async with await AsyncConnection.connect(settings.postgres_dsn) as conn:
            resolved_table = await _resolve_vector_table(conn, schema, configured_table)
            display_table = resolved_table
            qualified_table = f"{schema}.{resolved_table}"
            async with conn.cursor() as cur:
                await cur.execute("SELECT 1")
                await cur.fetchone()
                table_exists = await _table_exists(conn, qualified_table)
        status: DependencyState = "ok" if table_exists else "warn"
        message = (
            "Connected and vector table exists"
            if table_exists
            else "Connected, but vector table does not exist yet"
        )
        return PostgresStatus(
            status=status,
            message=message,
            schema=schema,
            table=display_table,
        )
    except Exception as exc:
        return PostgresStatus(
            status="error",
            message=f"PostgreSQL unavailable: {exc}",
            schema=schema,
            table=display_table,
        )


async def _ollama_dependency_status(settings: Settings) -> OllamaStatus:
    status: DependencyState
    message: str
    try:
        vector = await get_embedder().embed_query("health-check")
        dim = len(vector)
        expected = settings.embedding_dimensions
        if dim != expected:
            status = "warn"
            message = f"Ollama reachable, but embedding dim mismatch ({dim} != {expected})"
        else:
            status = "ok"
            message = "Ollama reachable and embedding model ready"
    except Exception as exc:
        status = "error"
        message = f"Ollama unavailable: {exc}"
    return OllamaStatus(
        status=status,
        message=message,
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
        embed_model=settings.ollama_embed_model,
    )


async def _queue_dependency_status(settings: Settings) -> QueueStatus:
    schema = safe_identifier(settings.postgres_schema)

    try:
        async with await AsyncConnection.connect(settings.postgres_dsn) as conn:
            snapshot = await _load_queue_snapshot(conn, schema=schema)
        return _queue_status_from_snapshot(snapshot)
    except Exception as exc:
        return QueueStatus(
            status="error",
            message=f"Queue unavailable: {exc}",
            pending_jobs=0,
            worker_count=0,
            last_heartbeat_utc=None,
        )


async def _load_queue_snapshot(conn: AsyncConnection[Any], *, schema: str) -> QueueSnapshot:
    jobs_table_exists = await _table_exists(conn, f"{schema}.procrastinate_jobs")
    workers_table_exists = await _table_exists(conn, f"{schema}.procrastinate_workers")
    pending_jobs = await _count_rows(conn, f"{schema}.procrastinate_jobs") if jobs_table_exists else 0
    worker_count = (
        await _count_rows(conn, f"{schema}.procrastinate_workers") if workers_table_exists else 0
    )
    heartbeat = await _latest_worker_heartbeat(conn, schema=schema) if workers_table_exists else None
    return QueueSnapshot(
        jobs_table_exists=jobs_table_exists,
        workers_table_exists=workers_table_exists,
        pending_jobs=pending_jobs,
        worker_count=worker_count,
        heartbeat=heartbeat,
    )


def _queue_status_from_snapshot(snapshot: QueueSnapshot) -> QueueStatus:
    if not snapshot.jobs_table_exists:
        return QueueStatus(
            status="warn",
            message="Queue schema not initialized (procrastinate_jobs missing)",
            pending_jobs=snapshot.pending_jobs,
            worker_count=snapshot.worker_count,
            last_heartbeat_utc=snapshot.heartbeat,
        )
    if snapshot.worker_count == 0:
        return QueueStatus(
            status="warn",
            message="Queue reachable, but no worker heartbeat found",
            pending_jobs=snapshot.pending_jobs,
            worker_count=snapshot.worker_count,
            last_heartbeat_utc=snapshot.heartbeat,
        )
    return QueueStatus(
        status="ok",
        message="Queue reachable and workers registered",
        pending_jobs=snapshot.pending_jobs,
        worker_count=snapshot.worker_count,
        last_heartbeat_utc=snapshot.heartbeat,
    )


async def _latest_worker_heartbeat(conn: AsyncConnection[Any], *, schema: str) -> str | None:
    heartbeat_col = await _resolve_first_existing_column(
        conn,
        schema=schema,
        table="procrastinate_workers",
        columns=("last_heartbeat", "updated_at", "created_at"),
    )
    if heartbeat_col is None:
        return None
    async with conn.cursor() as cur:
        await cur.execute(f"SELECT MAX({heartbeat_col})::text FROM {schema}.procrastinate_workers")
        row = await cur.fetchone()
    return str(row[0]) if row and row[0] else None


async def _resolve_first_existing_column(
    conn: AsyncConnection[Any],
    *,
    schema: str,
    table: str,
    columns: tuple[str, ...],
) -> str | None:
    for column in columns:
        if await _column_exists(conn, schema, table, column):
            return column
    return None


async def _count_rows(conn: AsyncConnection[Any], qualified_table: str) -> int:
    async with conn.cursor() as cur:
        await cur.execute(f"SELECT COUNT(*) FROM {qualified_table}")
        row = await cur.fetchone()
    return int(row[0]) if row else 0


async def _stats_and_last_job(settings: Settings) -> tuple[StatusStats, LastIngestJob | None]:
    schema = safe_identifier(settings.postgres_schema)
    configured_table = safe_identifier(settings.collection_name)
    ingest_table = "ingest_jobs"

    chunks_count = 0
    ingest_jobs_total = 0
    by_status: dict[IngestJobState, int] = {
        "queued": 0,
        "running": 0,
        "completed": 0,
        "failed": 0,
    }
    last_job: LastIngestJob | None = None

    try:
        async with await AsyncConnection.connect(
            settings.postgres_dsn, row_factory=dict_row
        ) as conn:
            resolved_table = await _resolve_vector_table(conn, schema, configured_table)
            chunks_count = await _count_rows_if_exists(conn, f"{schema}.{resolved_table}")

            if await _table_exists(conn, f"{schema}.{ingest_table}"):
                ingest_jobs_total = await _count_rows(conn, f"{schema}.{ingest_table}")
                by_status = await _load_job_status_counts(conn, schema=schema, ingest_table=ingest_table)
                last_job = await _load_last_ingest_job(conn, schema=schema, ingest_table=ingest_table)
    except Exception:
        logger.exception("Failed to load ingestion stats for health details")

    return (
        StatusStats(
            chunks_count=chunks_count,
            ingest_jobs_total=ingest_jobs_total,
            ingest_jobs_by_status=IngestJobsByStatus(
                queued=by_status["queued"],
                running=by_status["running"],
                completed=by_status["completed"],
                failed=by_status["failed"],
            ),
        ),
        last_job,
    )


async def _count_rows_if_exists(conn: AsyncConnection[Any], qualified_table: str) -> int:
    if not await _table_exists(conn, qualified_table):
        return 0
    return await _count_rows(conn, qualified_table)


async def _load_job_status_counts(
    conn: AsyncConnection[Any],
    *,
    schema: str,
    ingest_table: str,
) -> dict[IngestJobState, int]:
    by_status: dict[IngestJobState, int] = {
        "queued": 0,
        "running": 0,
        "completed": 0,
        "failed": 0,
    }
    async with conn.cursor() as cur:
        await cur.execute(
            f"""
            SELECT status, COUNT(*)::int AS count
            FROM {schema}.{ingest_table}
            GROUP BY status
            """
        )
        rows = await cur.fetchall()
    for row in rows:
        raw_status = str(row["status"])
        if raw_status in by_status:
            by_status[cast(IngestJobState, raw_status)] = int(row["count"])
    return by_status


async def _load_last_ingest_job(
    conn: AsyncConnection[Any],
    *,
    schema: str,
    ingest_table: str,
) -> LastIngestJob | None:
    async with conn.cursor() as cur:
        await cur.execute(
            f"""
            SELECT job_id, status, progress_message, updated_at::text AS updated_at, error
            FROM {schema}.{ingest_table}
            ORDER BY updated_at DESC
            LIMIT 1
            """
        )
        row = await cur.fetchone()
    if not row:
        return None
    return LastIngestJob(
        job_id=str(row["job_id"]),
        status=str(row["status"]),
        progress_message=str(row["progress_message"]),
        updated_at_utc=str(row["updated_at"]),
        error=str(row["error"]) if row.get("error") else None,
    )
