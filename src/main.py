"""FastAPI entrypoint for the RAG backend."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api import router
from src.config import get_settings
from src.observability import RequestContextMiddleware, RequestIdFilter

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s [%(name)s] [rid=%(request_id)s] %(message)s",
    )
    root_logger = logging.getLogger()
    request_id_filter = RequestIdFilter()
    for handler in root_logger.handlers:
        if not any(isinstance(existing, RequestIdFilter) for existing in handler.filters):
            handler.addFilter(request_id_filter)
    logger.info("Starting %s in %s mode", settings.app_name, settings.app_env)
    yield


_settings = get_settings()
app = FastAPI(title=_settings.app_name, version=_settings.app_version, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in _settings.cors_origins.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequestContextMiddleware)
app.include_router(router)
