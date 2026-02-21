"""API package and router composition."""

from __future__ import annotations

from datetime import UTC, datetime
import re

from fastapi import APIRouter
from psycopg import AsyncConnection
from psycopg.rows import dict_row

from src.api.documents import router as documents_router
from src.api.query import router as query_router
from src.config import get_settings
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

router = APIRouter()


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

    dependency_states = {
        postgres_dependency.status,
        ollama_dependency.status,
        queue_dependency.status,
    }
    if "error" in dependency_states:
        overall_status = "error"
    elif "warn" in dependency_states:
        overall_status = "degraded"
    else:
        overall_status = "ok"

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


def _safe_identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise ValueError(f"Invalid SQL identifier '{value}'")
    return value


async def _table_exists(conn: AsyncConnection, qualified_name: str) -> bool:
    async with conn.cursor() as cur:
        await cur.execute("SELECT to_regclass(%s)", (qualified_name,))
        row = await cur.fetchone()
    if not row:
        return False
    if isinstance(row, dict):
        # Handles dict_row cursors used by stats queries.
        return bool(next(iter(row.values()), None))
    return bool(row[0])


async def _resolve_vector_table(conn: AsyncConnection, schema: str, configured_table: str) -> str:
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


async def _column_exists(conn: AsyncConnection, schema: str, table: str, column: str) -> bool:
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


async def _postgres_dependency_status(settings) -> PostgresStatus:
    configured_table = _safe_identifier(settings.collection_name)
    schema = _safe_identifier(settings.postgres_schema)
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
        status = "ok" if table_exists else "warn"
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


async def _ollama_dependency_status(settings) -> OllamaStatus:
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


async def _queue_dependency_status(settings) -> QueueStatus:
    schema = _safe_identifier(settings.postgres_schema)
    pending_jobs = 0
    worker_count = 0
    heartbeat: str | None = None

    try:
        async with await AsyncConnection.connect(settings.postgres_dsn) as conn:
            jobs_table_exists = await _table_exists(conn, f"{schema}.procrastinate_jobs")
            workers_table_exists = await _table_exists(conn, f"{schema}.procrastinate_workers")

            if jobs_table_exists:
                async with conn.cursor() as cur:
                    await cur.execute(f"SELECT COUNT(*) FROM {schema}.procrastinate_jobs")
                    row = await cur.fetchone()
                    pending_jobs = int(row[0]) if row else 0

            if workers_table_exists:
                async with conn.cursor() as cur:
                    await cur.execute(f"SELECT COUNT(*) FROM {schema}.procrastinate_workers")
                    row = await cur.fetchone()
                    worker_count = int(row[0]) if row else 0

                heartbeat_col = None
                for candidate in ("last_heartbeat", "updated_at", "created_at"):
                    if await _column_exists(conn, schema, "procrastinate_workers", candidate):
                        heartbeat_col = candidate
                        break

                if heartbeat_col:
                    async with conn.cursor() as cur:
                        await cur.execute(
                            f"SELECT MAX({heartbeat_col})::text FROM {schema}.procrastinate_workers"
                        )
                        row = await cur.fetchone()
                        heartbeat = str(row[0]) if row and row[0] else None

            if not jobs_table_exists:
                return QueueStatus(
                    status="warn",
                    message="Queue schema not initialized (procrastinate_jobs missing)",
                    pending_jobs=pending_jobs,
                    worker_count=worker_count,
                    last_heartbeat_utc=heartbeat,
                )

            if worker_count == 0:
                return QueueStatus(
                    status="warn",
                    message="Queue reachable, but no worker heartbeat found",
                    pending_jobs=pending_jobs,
                    worker_count=worker_count,
                    last_heartbeat_utc=heartbeat,
                )

            return QueueStatus(
                status="ok",
                message="Queue reachable and workers registered",
                pending_jobs=pending_jobs,
                worker_count=worker_count,
                last_heartbeat_utc=heartbeat,
            )
    except Exception as exc:
        return QueueStatus(
            status="error",
            message=f"Queue unavailable: {exc}",
            pending_jobs=0,
            worker_count=0,
            last_heartbeat_utc=None,
        )


async def _stats_and_last_job(settings) -> tuple[StatusStats, LastIngestJob | None]:
    schema = _safe_identifier(settings.postgres_schema)
    configured_table = _safe_identifier(settings.collection_name)
    ingest_table = "ingest_jobs"

    chunks_count = 0
    ingest_jobs_total = 0
    by_status = {"queued": 0, "running": 0, "completed": 0, "failed": 0}
    last_job: LastIngestJob | None = None

    try:
        async with await AsyncConnection.connect(settings.postgres_dsn, row_factory=dict_row) as conn:
            resolved_table = await _resolve_vector_table(conn, schema, configured_table)
            if await _table_exists(conn, f"{schema}.{resolved_table}"):
                async with conn.cursor() as cur:
                    await cur.execute(f"SELECT COUNT(*) AS count FROM {schema}.{resolved_table}")
                    row = await cur.fetchone()
                    chunks_count = int(row["count"]) if row else 0

            if await _table_exists(conn, f"{schema}.{ingest_table}"):
                async with conn.cursor() as cur:
                    await cur.execute(f"SELECT COUNT(*) AS count FROM {schema}.{ingest_table}")
                    row = await cur.fetchone()
                    ingest_jobs_total = int(row["count"]) if row else 0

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
                        status = str(row["status"])
                        if status in by_status:
                            by_status[status] = int(row["count"])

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
                    if row:
                        last_job = LastIngestJob(
                            job_id=str(row["job_id"]),
                            status=str(row["status"]),
                            progress_message=str(row["progress_message"]),
                            updated_at_utc=str(row["updated_at"]),
                            error=str(row["error"]) if row.get("error") else None,
                        )
    except Exception:
        pass

    return (
        StatusStats(
            chunks_count=chunks_count,
            ingest_jobs_total=ingest_jobs_total,
            ingest_jobs_by_status=IngestJobsByStatus(**by_status),
        ),
        last_job,
    )


router.include_router(documents_router)
router.include_router(query_router)
