"""CLI helper to reset all ingested vectors/chunks."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from psycopg import AsyncConnection

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.config import get_settings
from src.dependencies import get_vector_store
from src.utils.sql import safe_identifier


async def main() -> None:
    store = get_vector_store()
    await store.reset_collection()
    await store.close()
    settings = get_settings()
    schema = safe_identifier(settings.postgres_schema)
    ingestion_state_table = safe_identifier(settings.ingestion_state_table)
    qualified_state_table = f"{schema}.{ingestion_state_table}"
    qualified_jobs_table = f"{schema}.ingest_jobs"

    async with await AsyncConnection.connect(settings.postgres_dsn) as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                f"""
                CREATE TABLE IF NOT EXISTS {qualified_state_table} (
                    collection_name TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    file_hash TEXT NOT NULL,
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                    PRIMARY KEY (collection_name, file_path)
                )
                """
            )
            table_candidates = [
                (
                    qualified_jobs_table,
                    f"DELETE FROM {qualified_jobs_table}",
                    None,
                ),
                (
                    qualified_state_table,
                    f"DELETE FROM {qualified_state_table}",
                    None,
                ),
                (
                    "procrastinate_jobs",
                    "DELETE FROM procrastinate_jobs WHERE queue_name = %s",
                    (settings.procrastinate_queue_name,),
                ),
            ]
            for regclass_name, delete_sql, params in table_candidates:
                await cur.execute("SELECT to_regclass(%s)", (regclass_name,))
                row = await cur.fetchone()
                if not row or row[0] is None:
                    continue
                if params is None:
                    await cur.execute(delete_sql)
                else:
                    await cur.execute(delete_sql, params)
        await conn.commit()

    print("Ingested data reset: collection and PostgreSQL ingestion state/job state cleared.")


if __name__ == "__main__":
    asyncio.run(main())
