import logging

from llama_index.core import Settings, VectorStoreIndex
from llama_index.core.postprocessor import SentenceTransformerRerank
from llama_index.core.query_engine import RetrieverQueryEngine
from llama_index.core.retrievers import QueryFusionRetriever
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


def build_query_engine(
    similarity_top_k: int | None = None,
    table_name: str | None = None,
    redis_namespace: str | None = None,
) -> RetrieverQueryEngine:
    """Build hybrid retriever and fallback to vector-only if BM25 is unavailable."""
    top_k = similarity_top_k if similarity_top_k is not None else settings.similarity_top_k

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

    vector_retriever = index.as_retriever(similarity_top_k=top_k)
    retriever = vector_retriever

    try:
        # BM25 depends on Redis docstore; if it's empty/unavailable, keep vector retrieval working.
        bm25_retriever = BM25Retriever.from_defaults(
            docstore=build_docstore(namespace=redis_namespace),
            similarity_top_k=top_k,
        )
        retriever = QueryFusionRetriever(
            [vector_retriever, bm25_retriever],
            similarity_top_k=top_k,
            num_queries=1,
            mode="relative_score",
            use_async=False,
        )
    except Exception:
        logger.warning("BM25 unavailable; using vector-only retrieval.", exc_info=True)

    reranker = SentenceTransformerRerank(
        model=settings.rerank_model,
        top_n=settings.rerank_top_n,
    )

    return RetrieverQueryEngine.from_args(
        retriever=retriever,
        node_postprocessors=[reranker],
        llm=llm,
    )
