import asyncio
import logging
from threading import Lock

from mcp.server.fastmcp import FastMCP

from src.config import get_settings
from src.ingestion.pipeline import build_embed_model
from src.query.engine import KnowledgeRetriever, build_reranker, build_retriever
from src.query.models import SearchResponse
from src.tenancy import get_current_organization_id

logger = logging.getLogger(__name__)

_retrievers: dict[str, KnowledgeRetriever] = {}
_retriever_lock = Lock()
_settings = get_settings()


def warm_models() -> None:
    """Load organization-independent ML models during application startup."""
    build_embed_model()
    build_reranker()


def warm_retriever(organization_id: str) -> KnowledgeRetriever:
    """Build and cache an isolated retriever for one organization."""
    if organization_id not in _retrievers:
        with _retriever_lock:
            if organization_id not in _retrievers:
                logger.info("Building organization-scoped knowledge retriever")
                _retrievers[organization_id] = build_retriever(organization_id)
                logger.info("Organization-scoped knowledge retriever ready")
    return _retrievers[organization_id]


mcp = FastMCP(
    "Knowledge Base Assistant",
    host=_settings.host,
    port=_settings.port,
    stateless_http=True,
    json_response=True,
)


@mcp.tool()
async def search_knowledge(query: str) -> SearchResponse:
    """
    Retrieve ranked evidence from the user's private knowledge base.

    This tool must be called for:
    - personal data (e.g. account number, IBAN, salary)
    - contracts
    - invoices
    - financial information
    - any question about stored documents

    Do not answer these questions directly.
    Always call this tool first.
    """
    try:
        organization_id = get_current_organization_id()
        retriever = await asyncio.to_thread(warm_retriever, organization_id)
        return await asyncio.to_thread(retriever.search, query)
    except ValueError:
        raise
    except Exception as exc:
        logger.exception("Knowledge retrieval failed")
        raise RuntimeError("Knowledge retrieval is temporarily unavailable.") from exc


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logger.info("Starting legacy MCP SSE server on %s:%s", _settings.host, _settings.port)
    mcp.run(transport="sse")
