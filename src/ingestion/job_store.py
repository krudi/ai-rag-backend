"""PostgreSQL-backed storage for ingestion job status."""

from __future__ import annotations

import json
from dataclasses import dataclass

from psycopg import AsyncConnection
from psycopg.rows import dict_row

from src.config import Settings
from src.models.schemas import IngestResponse
from src.utils.sql import safe_identifier


@dataclass(slots=True)
class StoredJob:
    job_id: str
    folder_path: str
    collection_name: str
    status: str
    progress_message: str
    created_at: str
    result: IngestResponse | None
    error: str | None


def _jobs_table(settings: Settings) -> str:
    schema = safe_identifier(settings.postgres_schema)
    return f"{schema}.ingest_jobs"


async def ensure_jobs_table(settings: Settings) -> None:
    table = _jobs_table(settings)
    sql = f"""
    CREATE TABLE IF NOT EXISTS {table} (
        job_id TEXT PRIMARY KEY,
        folder_path TEXT NOT NULL,
        collection_name TEXT NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'completed', 'failed')),
        progress_message TEXT NOT NULL,
        result_json JSONB,
        error TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );

    CREATE INDEX IF NOT EXISTS idx_ingest_jobs_status
        ON {table} (status);

    CREATE INDEX IF NOT EXISTS idx_ingest_jobs_created_at
        ON {table} (created_at DESC);
    """
    async with await AsyncConnection.connect(settings.postgres_dsn) as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql)
        await conn.commit()


async def find_active_job(
    settings: Settings, folder_path: str, collection_name: str
) -> StoredJob | None:
    table = _jobs_table(settings)
    sql = f"""
    SELECT job_id, folder_path, collection_name, status, progress_message, created_at::text, result_json::text, error
    FROM {table}
    WHERE folder_path = %s
      AND collection_name = %s
      AND status IN ('queued', 'running')
    ORDER BY created_at DESC
    LIMIT 1
    """
    async with await AsyncConnection.connect(settings.postgres_dsn, row_factory=dict_row) as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql, (folder_path, collection_name))
            row = await cur.fetchone()
    if not row:
        return None
    return _row_to_job(row)


async def insert_job(
    settings: Settings, job_id: str, folder_path: str, collection_name: str
) -> StoredJob:
    table = _jobs_table(settings)
    sql = f"""
    INSERT INTO {table}
        (job_id, folder_path, collection_name, status, progress_message)
    VALUES (%s, %s, %s, 'queued', 'Queued')
    RETURNING job_id, folder_path, collection_name, status, progress_message, created_at::text, result_json::text, error
    """
    async with await AsyncConnection.connect(settings.postgres_dsn, row_factory=dict_row) as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql, (job_id, folder_path, collection_name))
            row = await cur.fetchone()
        await conn.commit()
    assert row is not None
    return _row_to_job(row)


async def get_job(settings: Settings, job_id: str) -> StoredJob | None:
    table = _jobs_table(settings)
    sql = f"""
    SELECT job_id, folder_path, collection_name, status, progress_message, created_at::text, result_json::text, error
    FROM {table}
    WHERE job_id = %s
    """
    async with await AsyncConnection.connect(settings.postgres_dsn, row_factory=dict_row) as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql, (job_id,))
            row = await cur.fetchone()
    if not row:
        return None
    return _row_to_job(row)


async def list_jobs(settings: Settings, limit: int) -> list[StoredJob]:
    table = _jobs_table(settings)
    sql = f"""
    SELECT job_id, folder_path, collection_name, status, progress_message, created_at::text, result_json::text, error
    FROM {table}
    ORDER BY created_at DESC
    LIMIT %s
    """
    async with await AsyncConnection.connect(settings.postgres_dsn, row_factory=dict_row) as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql, (limit,))
            rows = await cur.fetchall()
    return [_row_to_job(row) for row in rows]


async def cancel_job(settings: Settings, job_id: str) -> bool:
    table = _jobs_table(settings)
    sql = f"""
    UPDATE {table}
    SET status = 'failed',
        progress_message = 'Cancelled',
        error = 'Cancelled by user',
        updated_at = NOW()
    WHERE job_id = %s
      AND status IN ('queued', 'running')
    """
    async with await AsyncConnection.connect(settings.postgres_dsn) as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql, (job_id,))
            updated = cur.rowcount > 0
        await conn.commit()
    return updated


async def mark_job_running(settings: Settings, job_id: str) -> bool:
    table = _jobs_table(settings)
    sql = f"""
    UPDATE {table}
    SET status = 'running',
        progress_message = 'Running ingestion',
        updated_at = NOW()
    WHERE job_id = %s
      AND status = 'queued'
    """
    async with await AsyncConnection.connect(settings.postgres_dsn) as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql, (job_id,))
            updated = cur.rowcount > 0
        await conn.commit()
    return updated


async def update_job_progress(settings: Settings, job_id: str, message: str) -> None:
    table = _jobs_table(settings)
    sql = f"""
    UPDATE {table}
    SET progress_message = %s,
        updated_at = NOW()
    WHERE job_id = %s
      AND status = 'running'
    """
    async with await AsyncConnection.connect(settings.postgres_dsn) as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql, (message, job_id))
        await conn.commit()


async def mark_job_completed(settings: Settings, job_id: str, result: IngestResponse) -> bool:
    table = _jobs_table(settings)
    sql = f"""
    UPDATE {table}
    SET status = 'completed',
        progress_message = 'Completed',
        error = NULL,
        result_json = %s::jsonb,
        updated_at = NOW()
    WHERE job_id = %s
      AND status = 'running'
    """
    async with await AsyncConnection.connect(settings.postgres_dsn) as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql, (result.model_dump_json(), job_id))
            updated = cur.rowcount > 0
        await conn.commit()
    return updated


async def mark_job_failed(settings: Settings, job_id: str, error: str) -> bool:
    table = _jobs_table(settings)
    sql = f"""
    UPDATE {table}
    SET status = 'failed',
        progress_message = 'Failed',
        error = %s,
        updated_at = NOW()
    WHERE job_id = %s
      AND status = 'running'
    """
    async with await AsyncConnection.connect(settings.postgres_dsn) as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql, (error, job_id))
            updated = cur.rowcount > 0
        await conn.commit()
    return updated


def _row_to_job(row: dict[str, object]) -> StoredJob:
    result: IngestResponse | None = None
    result_raw = row.get("result_json")
    if isinstance(result_raw, str) and result_raw:
        result = IngestResponse.model_validate(json.loads(result_raw))
    return StoredJob(
        job_id=str(row["job_id"]),
        folder_path=str(row["folder_path"]),
        collection_name=str(row["collection_name"]),
        status=str(row["status"]),
        progress_message=str(row["progress_message"]),
        created_at=str(row["created_at"]),
        result=result,
        error=str(row["error"]) if row.get("error") else None,
    )
