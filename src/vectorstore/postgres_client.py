"""PostgreSQL vector/doc/index/kv storage operations via LlamaIndex."""

from __future__ import annotations

import inspect
import re
from collections.abc import Iterable

from llama_index.core import StorageContext, VectorStoreIndex
from llama_index.core.vector_stores.types import MetadataFilter, MetadataFilters
from llama_index.embeddings.ollama import OllamaEmbedding
from llama_index.storage.docstore.postgres import PostgresDocumentStore
from llama_index.storage.index_store.postgres import PostgresIndexStore
from llama_index.storage.kvstore.postgres import PostgresKVStore
from llama_index.vector_stores.postgres import PGVectorStore
from psycopg import AsyncConnection


class PostgresVectorStore:
    """Store and search chunks using PostgreSQL-backed LlamaIndex stores."""

    def __init__(
        self,
        host: str,
        port: int,
        database: str,
        user: str,
        password: str,
        schema_name: str,
        table_name: str,
        embed_dim: int,
        embed_model: OllamaEmbedding,
    ) -> None:
        self.host = host
        self.port = port
        self.database = database
        self.user = user
        self.password = password
        self.schema_name = schema_name
        self.table_name = table_name
        self.embed_dim = embed_dim
        self.embed_model = embed_model
        self._stores: dict[str, PGVectorStore] = {}
        self._storage_contexts: dict[str, StorageContext] = {}
        self._kv_stores: dict[str, PostgresKVStore] = {}

    async def ensure_collection(
        self,
        vector_size: int | None = None,
        collection_name: str | None = None,
    ) -> None:
        """Create vector/doc/index/kv tables if missing."""

        if vector_size and vector_size > 0:
            self.embed_dim = vector_size
        table = self._collection_table(collection_name)
        self._store(table)
        self._storage_context(table)

    async def reset_collection(self, collection_name: str | None = None) -> None:
        """Delete all vectors and doc/index/kv entries for a collection."""

        table = self._collection_table(collection_name)
        self._store(table).clear()

        doc_table = self._docstore_table(table)
        index_table = self._indexstore_table(table)
        kv_table = self._kvstore_table(table)
        tables = (doc_table, index_table, kv_table)
        async with await AsyncConnection.connect(self._dsn) as conn:
            async with conn.cursor() as cur:
                for current_table in tables:
                    qualified_name = f"{self.schema_name}.{current_table}"
                    await cur.execute("SELECT to_regclass(%s)", (qualified_name,))
                    row = await cur.fetchone()
                    if row and row[0]:
                        await cur.execute(f"TRUNCATE TABLE {qualified_name}")
            await conn.commit()

    async def delete_by_file_paths(
        self,
        file_paths: Iterable[str],
        collection_name: str | None = None,
    ) -> int:
        """Delete nodes by `file_path` metadata."""

        deleted = 0
        store = self._store(self._collection_table(collection_name))
        for file_path in file_paths:
            path = file_path.strip()
            if not path:
                continue
            store.delete_nodes(
                filters=MetadataFilters(filters=[MetadataFilter(key="file_path", value=path)])
            )
            deleted += 1
        return deleted

    def get_index(self, collection_name: str | None = None) -> VectorStoreIndex:
        """Return LlamaIndex wrapper backed by Postgres stores."""

        table = self._collection_table(collection_name)
        return VectorStoreIndex.from_vector_store(
            vector_store=self._store(table),
            storage_context=self._storage_context(table),
            embed_model=self.embed_model,
        )

    def get_storage_context(self, collection_name: str | None = None) -> StorageContext:
        """Return storage context for the target collection."""

        table = self._collection_table(collection_name)
        return self._storage_context(table)

    async def close(self) -> None:
        """Close internal SQLAlchemy engines."""

        for store in self._stores.values():
            maybe_awaitable = store.close()
            if inspect.isawaitable(maybe_awaitable):
                await maybe_awaitable
        self._stores.clear()
        self._storage_contexts.clear()
        self._kv_stores.clear()

    @property
    def _dsn(self) -> str:
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.database}"

    @staticmethod
    def _safe_identifier(value: str) -> str:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
            raise ValueError(
                f"Invalid SQL identifier '{value}'. Use only letters, digits, and underscore."
            )
        return value

    def _collection_table(self, collection_name: str | None = None) -> str:
        table = (collection_name or "").strip() or self.table_name
        return self._safe_identifier(table)

    @staticmethod
    def _docstore_table(table: str) -> str:
        return f"{table}_docstore"

    @staticmethod
    def _indexstore_table(table: str) -> str:
        return f"{table}_indexstore"

    @staticmethod
    def _kvstore_table(table: str) -> str:
        return f"{table}_kvstore"

    def _store(self, table: str) -> PGVectorStore:
        existing = self._stores.get(table)
        if existing is not None:
            return existing
        created = PGVectorStore.from_params(
            host=self.host,
            port=str(self.port),
            database=self.database,
            user=self.user,
            password=self.password,
            schema_name=self.schema_name,
            table_name=table,
            embed_dim=self.embed_dim,
            hybrid_search=False,
            perform_setup=True,
        )
        self._stores[table] = created
        return created

    def _storage_context(self, table: str) -> StorageContext:
        existing = self._storage_contexts.get(table)
        if existing is not None:
            return existing

        docstore = PostgresDocumentStore.from_params(
            host=self.host,
            port=str(self.port),
            database=self.database,
            user=self.user,
            password=self.password,
            namespace=table,
            table_name=self._docstore_table(table),
            schema_name=self.schema_name,
            perform_setup=True,
            use_jsonb=True,
        )
        index_store = PostgresIndexStore.from_params(
            host=self.host,
            port=str(self.port),
            database=self.database,
            user=self.user,
            password=self.password,
            namespace=table,
            table_name=self._indexstore_table(table),
            schema_name=self.schema_name,
            perform_setup=True,
            use_jsonb=True,
        )
        self._kv_stores[table] = PostgresKVStore.from_params(
            host=self.host,
            port=str(self.port),
            database=self.database,
            user=self.user,
            password=self.password,
            table_name=self._kvstore_table(table),
            schema_name=self.schema_name,
            perform_setup=True,
            use_jsonb=True,
        )

        context = StorageContext.from_defaults(
            docstore=docstore,
            index_store=index_store,
            vector_store=self._store(table),
        )
        self._storage_contexts[table] = context
        return context
