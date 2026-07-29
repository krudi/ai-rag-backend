from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from llama_index.core import Settings, VectorStoreIndex
from llama_index.core.base.base_retriever import BaseRetriever
from llama_index.core.postprocessor import SentenceTransformerRerank
from llama_index.core.retrievers import QueryFusionRetriever
from llama_index.core.retrievers.fusion_retriever import FUSION_MODES
from llama_index.core.vector_stores import (
    FilterCondition,
    FilterOperator,
    MetadataFilter,
    MetadataFilters,
)
from llama_index.retrievers.bm25 import BM25Retriever

from src.ingestion.config import settings
from src.ingestion.pipeline import (
    build_docstore,
    build_embed_model,
    build_vector_store,
)
from src.query.models import SearchResponse, SearchResult
from src.tenancy import tenant_storage


def _normalized_headings(value: Any) -> list[str]:
    if isinstance(value, str):
        heading = value.strip()
        return [heading] if heading else []
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if str(item).strip()]
    return []


def _page_metadata(metadata: dict[str, Any]) -> tuple[int | None, str | None]:
    value = metadata.get("page_number") or metadata.get("page_no") or metadata.get("page_label")
    if value is None:
        return None, None
    try:
        page_number = int(str(value))
    except (TypeError, ValueError):
        return None, str(value)
    return (page_number if page_number >= 1 else None), str(value)


@dataclass(slots=True)
class KnowledgeRetriever:
    """Hybrid retriever that returns evidence without invoking a generative LLM."""

    retriever: BaseRetriever
    reranker: SentenceTransformerRerank
    minimum_score: float | None = None

    def search(self, query: str) -> SearchResponse:
        normalized_query = query.strip()
        if not normalized_query:
            raise ValueError("Query must not be empty.")
        if len(normalized_query) > settings.max_query_length:
            raise ValueError(
                f"Query exceeds the maximum length of {settings.max_query_length} characters."
            )

        candidates = self.retriever.retrieve(normalized_query)
        ranked_nodes = self.reranker.postprocess_nodes(
            candidates,
            query_str=normalized_query,
        )

        results: list[SearchResult] = []
        for node_with_score in ranked_nodes:
            score = float(node_with_score.get_score() or 0.0)
            if self.minimum_score is not None and score < self.minimum_score:
                continue

            node = node_with_score.node
            metadata = dict(node.metadata or {})
            page_number, page_label = _page_metadata(metadata)
            file_path = metadata.get("file_path")
            file_name = metadata.get("file_name") or file_path or "unknown"
            document_id = getattr(node, "ref_doc_id", None) or metadata.get("document_id")

            results.append(
                SearchResult(
                    document_id=str(document_id) if document_id else None,
                    file_name=str(file_name),
                    file_path=str(file_path) if file_path else None,
                    page_number=page_number,
                    page_label=page_label,
                    headings=_normalized_headings(metadata.get("headings")),
                    text=node.get_content(),
                    score=score,
                )
            )

        return SearchResponse(
            query=normalized_query,
            results=results,
            result_count=len(results),
        )


def build_retriever(
    organization_id: str,
    similarity_top_k: int | None = None,
    table_name: str | None = None,
    redis_namespace: str | None = None,
    filters: dict[str, list[str]] | None = None,
) -> KnowledgeRetriever:
    """Build a hybrid vector/BM25 retriever with a cross-encoder reranker."""
    top_k = similarity_top_k if similarity_top_k is not None else settings.similarity_top_k
    storage = tenant_storage(organization_id, settings.table_name, settings.redis_namespace)
    resolved_table_name = table_name or storage.table_name
    resolved_redis_namespace = redis_namespace or storage.redis_namespace
    native_filters: list[MetadataFilter | MetadataFilters] = [
        MetadataFilter(
            key="organization_id",
            value=organization_id,
            operator=FilterOperator.EQ,
        )
    ]

    if filters:
        field_map = {
            "file_names": "file_name",
            "file_paths": "file_path",
            "headings": "headings",
        }
        for api_key, metadata_key in field_map.items():
            values = [
                str(value).strip() for value in filters.get(api_key, []) if str(value).strip()
            ]
            if not values:
                continue
            operator = (
                FilterOperator.IN if api_key in {"file_names", "file_paths"} else FilterOperator.ANY
            )
            native_filters.append(MetadataFilter(key=metadata_key, value=values, operator=operator))
    metadata_filters = MetadataFilters(filters=native_filters, condition=FilterCondition.AND)

    Settings.embed_model = build_embed_model()

    vector_store = build_vector_store(table_name=resolved_table_name)
    index = VectorStoreIndex.from_vector_store(vector_store=vector_store)

    vector_retriever = index.as_retriever(similarity_top_k=top_k, filters=metadata_filters)
    docstore = build_docstore(namespace=resolved_redis_namespace)
    stored_nodes = list(docstore.docs.values())
    retriever: BaseRetriever = vector_retriever
    if stored_nodes:
        bm25_retriever = BM25Retriever.from_defaults(
            nodes=stored_nodes,
            similarity_top_k=top_k,
            filters=metadata_filters,
        )
        retriever = QueryFusionRetriever(
            [vector_retriever, bm25_retriever],
            similarity_top_k=top_k,
            num_queries=1,
            mode=FUSION_MODES.RELATIVE_SCORE,
            use_async=False,
        )
    reranker = build_reranker()

    return KnowledgeRetriever(
        retriever=retriever,
        reranker=reranker,
        minimum_score=settings.retrieval_min_score,
    )


@lru_cache(maxsize=1)
def build_reranker() -> SentenceTransformerRerank:
    """Load the cross-encoder once and share it across tenant retrievers."""
    return SentenceTransformerRerank(
        model=settings.rerank_model,
        top_n=settings.rerank_top_n,
    )
