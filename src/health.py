"""Dependency health checks used by readiness probes."""

from concurrent.futures import ThreadPoolExecutor

import psycopg2
from pydantic import BaseModel, ConfigDict
from redis import Redis

from src.config import get_settings


class DependencyHealth(BaseModel):
    """Health status for one runtime dependency."""

    model_config = ConfigDict(extra="forbid")

    ok: bool
    detail: str


class ReadinessReport(BaseModel):
    """Aggregated dependency readiness without exposing connection secrets."""

    model_config = ConfigDict(extra="forbid")

    ready: bool
    postgres: DependencyHealth
    redis: DependencyHealth


def check_postgres() -> DependencyHealth:
    settings = get_settings()
    try:
        with (
            psycopg2.connect(settings.postgres_dsn, connect_timeout=2) as connection,
            connection.cursor() as cursor,
        ):
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception as exc:
        return DependencyHealth(ok=False, detail=type(exc).__name__)
    return DependencyHealth(ok=True, detail="available")


def check_redis() -> DependencyHealth:
    settings = get_settings()
    try:
        client = Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            db=settings.redis_db,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
        client.ping()
    except Exception as exc:
        return DependencyHealth(ok=False, detail=type(exc).__name__)
    return DependencyHealth(ok=True, detail="available")


def check_readiness() -> ReadinessReport:
    """Check independent dependencies concurrently to keep probes bounded."""
    with ThreadPoolExecutor(max_workers=2) as executor:
        postgres_future = executor.submit(check_postgres)
        redis_future = executor.submit(check_redis)
        postgres = postgres_future.result()
        redis = redis_future.result()
    return ReadinessReport(
        ready=postgres.ok and redis.ok,
        postgres=postgres,
        redis=redis,
    )
