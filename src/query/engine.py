import os

from llama_index.core import Settings, VectorStoreIndex
from llama_index.core.postprocessor import SentenceTransformerRerank
from llama_index.core.query_engine import RetrieverQueryEngine
from llama_index.core.retrievers import QueryFusionRetriever
from llama_index.core.retrievers.fusion_retriever import FUSION_MODES
from llama_index.core.vector_stores import (
    FilterCondition,
    FilterOperator,
    MetadataFilter,
    MetadataFilters,
)
from llama_index.llms.bedrock_converse import BedrockConverse
from llama_index.retrievers.bm25 import BM25Retriever

from src.ingestion.config import settings
from src.ingestion.pipeline import (
    build_docstore,
    build_embed_model,
    build_vector_store,
    resolve_docstore_namespace,
)

SYSTEM_PROMPT = (
    "You are a helpful assistant. Answer based on the document context provided. "
    "When you can, give the specific information the user asked for; if it's not "
    "in the context, say so."
)


def build_query_engine(
    similarity_top_k: int | None = None,
    table_name: str | None = None,
    redis_namespace: str | None = None,
    filters: dict[str, list[str]] | None = None,
    streaming: bool = False,
    use_async: bool = False,
) -> RetrieverQueryEngine:
    """Build a hybrid query engine (vector + BM25) with reranking."""
    top_k = similarity_top_k if similarity_top_k is not None else settings.similarity_top_k
    metadata_filters: MetadataFilters | None = None

    if filters:
        native_filters: list[MetadataFilter | MetadataFilters] = []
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
        if native_filters:
            metadata_filters = MetadataFilters(
                filters=native_filters, condition=FilterCondition.AND
            )

    Settings.embed_model = build_embed_model()

    if settings.bedrock_api_key:
        os.environ["AWS_BEARER_TOKEN_BEDROCK"] = settings.bedrock_api_key

    llm = BedrockConverse(
        model=settings.llm_model,
        region_name=settings.aws_region,
        system_prompt=SYSTEM_PROMPT,
    )
    Settings.llm = llm

    vector_store = build_vector_store(table_name=table_name)
    index = VectorStoreIndex.from_vector_store(vector_store=vector_store)

    vector_retriever = index.as_retriever(similarity_top_k=top_k, filters=metadata_filters)
    bm25_retriever = BM25Retriever.from_defaults(
        docstore=build_docstore(
            namespace=resolve_docstore_namespace(
                namespace=redis_namespace,
                table_name=table_name,
            )
        ),
        similarity_top_k=top_k,
        filters=metadata_filters,
    )
    hybrid_retriever = QueryFusionRetriever(
        [vector_retriever, bm25_retriever],
        similarity_top_k=top_k,
        num_queries=1,
        mode=FUSION_MODES.RELATIVE_SCORE,
        use_async=False,
    )
    reranker = SentenceTransformerRerank(
        model=settings.rerank_model,
        top_n=settings.rerank_top_n,
    )

    return RetrieverQueryEngine.from_args(
        retriever=hybrid_retriever,
        node_postprocessors=[reranker],
        llm=llm,
        streaming=streaming,
        use_async=use_async,
    )
