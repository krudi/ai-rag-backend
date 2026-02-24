from typing import TYPE_CHECKING, Any

from mcp.server.fastmcp import FastMCP

if TYPE_CHECKING:
    from src.query.engine import RetrieverQueryEngine

_engine: Any | None = None


def _get_engine() -> "RetrieverQueryEngine":
    """Build and cache query engine once per process."""
    global _engine
    if _engine is None:
        from src.query.engine import build_query_engine

        print("Building query engine...")
        _engine = build_query_engine()
        print("Query engine ready.")
    return _engine


mcp = FastMCP("Knowledge Base Assistant", host="0.0.0.0", port=8000)


@mcp.tool()
def search_knowledge(query: str) -> str:
    """
    Search the user's private knowledge base.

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
        engine = _get_engine()
        response = engine.query(query)
        sources = [
            node.metadata.get("file_name") or node.metadata.get("file_path", "unknown")
            for node in getattr(response, "source_nodes", [])
        ]
        unique_sources = list(dict.fromkeys(sources))
        if unique_sources:
            return f"{response}\n\nSources: {', '.join(unique_sources)}"
        return f"{response}\n\nSources: (none)"
    except Exception as exc:  # noqa: BLE001
        return f"Error querying knowledge base: {exc!s}"


if __name__ == "__main__":
    mcp.run(transport="sse")
