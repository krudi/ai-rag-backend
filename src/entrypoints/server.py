"""Unified ASGI entrypoint for health probes and MCP transports."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator

from fastapi import FastAPI, Response, status

from src.auth import TenantAssertionMiddleware, TenantAssertionVerifier
from src.config import get_settings
from src.entrypoints.mcp_server import mcp, warm_models
from src.health import ReadinessReport, check_readiness

settings = get_settings()
logger = logging.getLogger(__name__)


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    async with mcp.session_manager.run():
        warmup_task: asyncio.Task[None] | None = None
        if settings.warmup_retriever:
            logger.info("Warming embedding and reranking models")
            warmup_task = asyncio.create_task(asyncio.to_thread(warm_models))
        try:
            yield
        finally:
            if warmup_task is not None:
                warmup_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await warmup_task


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
    lifespan=lifespan,
)
assertion_verifier = (
    TenantAssertionVerifier(
        jwks_url=settings.rag_jwks_url,
        issuer=settings.rag_jwt_issuer,
        audience=settings.rag_jwt_audience,
    )
    if settings.rag_jwks_url and settings.rag_jwt_issuer
    else None
)
app.add_middleware(TenantAssertionMiddleware, verifier=assertion_verifier)


@app.get("/health", tags=["operations"])
async def health() -> dict[str, str]:
    """Process liveness probe."""
    return {"status": "ok", "version": settings.app_version}


@app.get("/ready", response_model=ReadinessReport, tags=["operations"])
async def ready(response: Response) -> ReadinessReport:
    """Dependency readiness probe."""
    report = await asyncio.to_thread(check_readiness)
    if not report.ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return report


# Streamable HTTP is the production transport. Keep legacy SSE mounted at the
# root for backward compatibility with older MCP clients.
mcp.settings.streamable_http_path = "/"
app.mount("/mcp", mcp.streamable_http_app())
app.mount("/", mcp.sse_app())


def main() -> None:
    import uvicorn

    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
    )


if __name__ == "__main__":
    main()
