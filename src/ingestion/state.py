"""PostgreSQL-backed state for incremental ingestion."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from psycopg import AsyncConnection
from psycopg.rows import tuple_row

from src.config import Settings
from src.utils.sql import safe_identifier


def compute_file_hash(path: Path) -> str:
    """Compute SHA-256 file hash."""

    hasher = hashlib.sha256()
    with path.open("rb") as file:
        while True:
            chunk = file.read(1024 * 1024)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


@dataclass(slots=True)
class IngestionStateStore:
    """PostgreSQL mapping of file paths to content hashes per collection."""

    settings: Settings
    collection_name: str
    _initialized: bool = False

    @property
    def _qualified_table(self) -> str:
        schema = safe_identifier(self.settings.postgres_schema)
        table = safe_identifier(self.settings.ingestion_state_table)
        return f"{schema}.{table}"

    async def load(self) -> dict[str, str]:
        await self._ensure_table()
        query = (
            f"SELECT file_path, file_hash FROM {self._qualified_table} WHERE collection_name = %s"
        )
        async with await AsyncConnection.connect(
            self.settings.postgres_dsn, row_factory=tuple_row
        ) as conn:
            async with conn.cursor() as cur:
                await cur.execute(query, (self.collection_name,))
                rows = await cur.fetchall()
        return {str(path): str(file_hash) for path, file_hash in rows}

    async def save(self, state: dict[str, str]) -> None:
        await self._ensure_table()
        delete_query = f"DELETE FROM {self._qualified_table} WHERE collection_name = %s"
        insert_query = (
            f"INSERT INTO {self._qualified_table} (collection_name, file_path, file_hash) "
            "VALUES (%s, %s, %s)"
        )

        async with await AsyncConnection.connect(self.settings.postgres_dsn) as conn:
            async with conn.cursor() as cur:
                await cur.execute(delete_query, (self.collection_name,))
                if state:
                    rows = [
                        (self.collection_name, file_path, file_hash)
                        for file_path, file_hash in state.items()
                    ]
                    await cur.executemany(insert_query, rows)
            await conn.commit()

    async def _ensure_table(self) -> None:
        if self._initialized:
            return
        create_sql = f"""
        CREATE TABLE IF NOT EXISTS {self._qualified_table} (
            collection_name TEXT NOT NULL,
            file_path TEXT NOT NULL,
            file_hash TEXT NOT NULL,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (collection_name, file_path)
        );
        """
        async with await AsyncConnection.connect(self.settings.postgres_dsn) as conn:
            async with conn.cursor() as cur:
                await cur.execute(create_sql)
            await conn.commit()
        self._initialized = True
