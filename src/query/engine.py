import logging

from llama_index.core import Settings, VectorStoreIndex
from llama_index.core.postprocessor import SentenceTransformerRerank
from llama_index.core.query_engine import RetrieverQueryEngine
from llama_index.core.retrievers import QueryFusionRetriever
from llama_index.core.vector_stores import FilterCondition, FilterOperator, MetadataFilter, MetadataFilters
from llama_index.llms.openai import OpenAI
from llama_index.llms.openai import utils as openai_utils
from llama_index.retrievers.bm25 import BM25Retriever

from src.ingestion.config import settings
from src.ingestion.pipeline import build_docstore, build_embed_model, build_vector_store

SYSTEM_PROMPT = (
    "You are a helpful assistant. Answer based on the document context provided. "
    "When you can, give the specific information the user asked for; if it's not "
    "in the context, say so."
)

# @todo: remove later when I have a better way of handling local vs. OpenAI models (e.g. separate settings vars, separate LLM classes, etc.)
DEFAULT_LOCAL_CONTEXT_WINDOW = 32768
logger = logging.getLogger(__name__)

def _register_openai_compatible_local_model(model_name: str) -> None:
    """Allow local OpenAI-compatible model names (e.g. qwen2.5:3b)."""
    if model_name in openai_utils.ALL_AVAILABLE_MODELS:
        return
    openai_utils.ALL_AVAILABLE_MODELS[model_name] = DEFAULT_LOCAL_CONTEXT_WINDOW
    openai_utils.CHAT_MODELS[model_name] = DEFAULT_LOCAL_CONTEXT_WINDOW


def _build_metadata_filters(filters: dict[str, list[str]] | None) -> MetadataFilters | None:
    """Convert API filters into native LlamaIndex MetadataFilters."""
    if not filters:
        return None

    metadata_filters: list[MetadataFilter] = []
    field_map = {
        "file_names": "file_name",
        "file_paths": "file_path",
        "headings": "headings",
    }
    for api_key, metadata_key in field_map.items():
        values = [str(value).strip() for value in filters.get(api_key, []) if str(value).strip()]
        if not values:
            continue
        operator = FilterOperator.IN if api_key in {"file_names", "file_paths"} else FilterOperator.ANY
        metadata_filters.append(MetadataFilter(key=metadata_key, value=values, operator=operator))

    if not metadata_filters:
        return None
    return MetadataFilters(filters=metadata_filters, condition=FilterCondition.AND)


def build_query_engine(
    similarity_top_k: int | None = None,
    table_name: str | None = None,
    redis_namespace: str | None = None,
    filters: dict[str, list[str]] | None = None,
    streaming: bool = False,
    use_async: bool = False,
) -> RetrieverQueryEngine:
    """Build hybrid retriever and fallback to vector-only if BM25 is unavailable."""
    top_k = similarity_top_k if similarity_top_k is not None else settings.similarity_top_k
    candidate_k = max(1, min(top_k, settings.rerank_max_candidates))
    metadata_filters = _build_metadata_filters(filters)

    Settings.embed_model = build_embed_model()

    # @todo: remove later when I have a better way of handling local vs. OpenAI models (e.g. separate settings vars, separate LLM classes, etc.)
    _register_openai_compatible_local_model(settings.llm_model)
    llm = OpenAI(
        model=settings.llm_model,
        api_key=settings.openai_api_key,
        system_prompt=SYSTEM_PROMPT,
        **({"api_base": settings.openai_base_url} if settings.openai_base_url else {}),
    )
    Settings.llm = llm

    vector_store = build_vector_store(table_name=table_name)
    index = VectorStoreIndex.from_vector_store(vector_store=vector_store)

    vector_retriever = index.as_retriever(similarity_top_k=candidate_k, filters=metadata_filters)
    retriever = vector_retriever

    try:
        # BM25 depends on Redis docstore; if it's empty/unavailable, keep vector retrieval working.
        bm25_retriever = BM25Retriever.from_defaults(
            docstore=build_docstore(namespace=redis_namespace),
            similarity_top_k=candidate_k,
            filters=metadata_filters,
        )
        retriever = QueryFusionRetriever(
            [vector_retriever, bm25_retriever],
            similarity_top_k=candidate_k,
            num_queries=1,
            mode="relative_score",
            use_async=False,
        )
    except Exception:
        logger.warning("BM25 unavailable; using vector-only retrieval.", exc_info=True)

    postprocessors = []
    try:
        reranker = SentenceTransformerRerank(
            model=settings.rerank_model,
            top_n=min(settings.rerank_top_n, candidate_k),
        )
        postprocessors = [reranker]
    except Exception:
        logger.warning("Reranker unavailable; continuing without rerank.", exc_info=True)

    return RetrieverQueryEngine.from_args(
        retriever=retriever,
        node_postprocessors=postprocessors,
        llm=llm,
        streaming=streaming,
        use_async=use_async,
    )
