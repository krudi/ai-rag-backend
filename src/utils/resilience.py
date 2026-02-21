"""Retry helpers."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")


async def retry_async(
    fn: Callable[[], Awaitable[T]],
    *,
    retries: int,
    base_delay_ms: int,
) -> T:
    """Retry async function with linear backoff."""

    attempt = 0
    while True:
        try:
            return await fn()
        except Exception:
            if attempt >= retries:
                raise
            attempt += 1
            await asyncio.sleep((base_delay_ms * attempt) / 1000)
