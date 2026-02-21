"""Hybrid retrieval logic over LlamaIndex PostgreSQL stores."""

from __future__ import annotations

import logging

from llama_index.core.retrievers import QueryFusionRetriever
from llama_index.core.retrievers.fusion_retriever import FUSION_MODES
from llama_index.core.schema import NodeWithScore
from llama_index.core.vector_stores.types import (
    FilterCondition,
    FilterOperator,
    MetadataFilter,
    MetadataFilters,
)
from llama_index.retrievers.bm25 import BM25Retriever

from src.utils.ttl_cache import TTLCache
from src.vectorstore.postgres_client import PostgresVectorStore

logger = logging.getLogger(__name__)


class Retriever:
    """Fetch top-k relevant chunks with hybrid retrieval and RRF fusion."""

    def __init__(
        self,
        vector_store: PostgresVectorStore,
        *,
        cache_ttl_seconds: int = 60,
        cache_max_size: int = 512,
        hybrid_enabled: bool = True,
        bm25_top_k: int = 8,
    ) -> None:
        self.vector_store = vector_store
        self.hybrid_enabled = hybrid_enabled
        self.bm25_top_k = max(1, bm25_top_k)
        self._search_cache: TTLCache[tuple[str, int, str, str], list[dict]] = TTLCache(
            max_size=cache_max_size,
            ttl_seconds=cache_ttl_seconds,
        )

    async def retrieve(
        self,
        query: str,
        top_k: int,
        filters: dict[str, list[str]] | None = None,
        collection_name: str | None = None,
    ) -> list[dict]:
        """Return top-k relevant chunks for query."""

        normalized_query = query.strip()
        target_collection = (collection_name or "").strip()
        normalized_filters = self._normalize_filters(filters)
        cache_key = (normalized_query, top_k, normalized_filters, target_collection)
        cached_hits = self._search_cache.get(cache_key)
        if cached_hits is not None:
            return cached_hits

        index = self.vector_store.get_index(target_collection or None)
        metadata_filters = self._metadata_filters(filters)

        candidate_k = max(top_k, self.bm25_top_k)
        vector_retriever = index.as_retriever(
            similarity_top_k=candidate_k,
            filters=metadata_filters,
        )

        nodes: list[NodeWithScore]
        if self.hybrid_enabled:
            storage_context = self.vector_store.get_storage_context(target_collection or None)
            try:
                bm25_retriever = BM25Retriever.from_defaults(
                    docstore=storage_context.docstore,
                    similarity_top_k=candidate_k,
                    skip_stemming=True,
                    filters=metadata_filters,
                )
                fusion = QueryFusionRetriever(
                    retrievers=[vector_retriever, bm25_retriever],
                    llm=None,
                    mode=FUSION_MODES.RECIPROCAL_RANK,
                    similarity_top_k=candidate_k,
                    num_queries=1,
                    use_async=False,
                )
                nodes = fusion.retrieve(normalized_query)
            except ValueError as exc:
                logger.warning("BM25 unavailable for query '%s', using vector-only: %s", normalized_query, exc)
                nodes = vector_retriever.retrieve(normalized_query)
        else:
            nodes = vector_retriever.retrieve(normalized_query)

        hits: list[dict] = []
        for node_with_score in nodes:
            node = node_with_score.node
            payload = dict(node.metadata)
            payload["text"] = node.get_content()
            payload["chunk_id"] = node.node_id
            hits.append(
                {
                    "id": node.node_id,
                    "score": float(node_with_score.score or 0.0),
                    "payload": payload,
                }
            )
        self._search_cache.set(cache_key, hits)
        return hits

    @staticmethod
    def _normalize_filters(filters: dict[str, list[str]] | None) -> str:
        if not filters:
            return ""
        parts: list[str] = []
        for key in sorted(filters.keys()):
            values = sorted(
                {value.strip() for value in filters.get(key, []) if value and value.strip()}
            )
            parts.append(f"{key}:{'|'.join(values)}")
        return ";".join(parts)

    @staticmethod
    def _metadata_filters(filters: dict[str, list[str]] | None) -> MetadataFilters | None:
        if not filters:
            return None
        mapped = {
            "file_names": "file_name",
            "file_paths": "file_path",
            "headings": "headings",
        }
        conditions: list[MetadataFilter] = []
        for key, metadata_key in mapped.items():
            values = [item.strip() for item in filters.get(key, []) if item.strip()]
            if not values:
                continue
            operator = FilterOperator.ANY if metadata_key == "headings" else FilterOperator.IN
            conditions.append(
                MetadataFilter(
                    key=metadata_key,
                    value=values,
                    operator=operator,
                )
            )
        if not conditions:
            return None
        return MetadataFilters(filters=conditions, condition=FilterCondition.AND)
