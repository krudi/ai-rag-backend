"""Dependency reachability checks used by health endpoints."""

from __future__ import annotations

import asyncio
import socket
from dataclasses import dataclass
from time import monotonic
from urllib.error import URLError
from urllib.request import Request, urlopen

import psycopg2

from src.config import Settings


@dataclass(frozen=True, slots=True)
class DependencyStatus:
    status: str
    message: str | None = None


@dataclass(frozen=True, slots=True)
class DependencyChecks:
    postgres: DependencyStatus
    redis: DependencyStatus
    provider: DependencyStatus


def _ok(message: str = "ok") -> DependencyStatus:
    return DependencyStatus(status="ok", message=message)


def _error(message: str) -> DependencyStatus:
    return DependencyStatus(status="error", message=message)


def _provider_models_url(base_url: str | None) -> str:
    if not base_url:
        return "https://api.openai.com/v1/models"
    normalized = base_url.rstrip("/")
    if normalized.endswith("/v1"):
        return f"{normalized}/models"
    return f"{normalized}/v1/models"


def check_postgres(settings: Settings) -> DependencyStatus:
    """Try a short Postgres connection."""
    timeout = max(1, int(settings.healthcheck_timeout_seconds))
    try:
        conn = psycopg2.connect(settings.postgres_dsn, connect_timeout=timeout)
        conn.close()
        return _ok()
    except Exception as exc:
        return _error(str(exc))


def check_redis(settings: Settings) -> DependencyStatus:
    """Try opening a TCP connection to Redis host/port."""
    try:
        with socket.create_connection(
            (settings.redis_host, settings.redis_port),
            timeout=settings.healthcheck_timeout_seconds,
        ):
            return _ok()
    except Exception as exc:
        return _error(str(exc))


def check_provider(settings: Settings) -> DependencyStatus:
    """Check OpenAI-compatible provider by calling models endpoint."""
    if not settings.openai_base_url and not settings.openai_api_key:
        return _error("OPENAI_API_KEY is required when OPENAI_BASE_URL is not set")

    url = _provider_models_url(settings.openai_base_url)
    headers = {"Accept": "application/json"}
    if settings.openai_api_key:
        headers["Authorization"] = f"Bearer {settings.openai_api_key}"

    request = Request(url, headers=headers, method="GET")
    try:
        with urlopen(request, timeout=settings.healthcheck_timeout_seconds) as response:
            if 200 <= response.status < 300:
                return _ok()
            return _error(f"HTTP {response.status}")
    except URLError as exc:
        return _error(str(exc.reason))
    except Exception as exc:
        return _error(str(exc))


def run_dependency_checks(settings: Settings) -> DependencyChecks:
    """Run all dependency checks used by health endpoints."""
    return DependencyChecks(
        postgres=check_postgres(settings),
        redis=check_redis(settings),
        provider=check_provider(settings),
    )


_checks_cache: tuple[float, DependencyChecks] | None = None
_checks_cache_lock = asyncio.Lock()


async def get_dependency_checks(settings: Settings, *, use_cache: bool = True) -> DependencyChecks:
    """Run dependency checks in parallel with a short in-process cache."""
    global _checks_cache

    now = monotonic()
    ttl = max(0.0, settings.healthcheck_cache_ttl_seconds)

    if use_cache and _checks_cache and now - _checks_cache[0] < ttl:
        return _checks_cache[1]

    async with _checks_cache_lock:
        now = monotonic()
        if use_cache and _checks_cache and now - _checks_cache[0] < ttl:
            return _checks_cache[1]

        postgres, redis, provider = await asyncio.gather(
            asyncio.to_thread(check_postgres, settings),
            asyncio.to_thread(check_redis, settings),
            asyncio.to_thread(check_provider, settings),
        )
        checks = DependencyChecks(postgres=postgres, redis=redis, provider=provider)
        _checks_cache = (monotonic(), checks)
        return checks
