"""Lazy Redis singleton shared by all cache modules."""

from __future__ import annotations

import asyncio
import logging

import redis.asyncio as aioredis

from app.config import get_settings

log = logging.getLogger(__name__)

_client: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    """Return the process-wide async Redis client, creating it on first use.

    The connection is lazy: no network I/O happens here, only on the first
    command. Values are stored as raw bytes (msgpack), so responses are not
    decoded.
    """
    global _client
    if _client is None:
        _client = aioredis.from_url(
            get_settings().redis_url,
            decode_responses=False,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
    return _client


async def redis_available() -> bool:
    """Ping Redis with a short timeout. Returns False on any failure."""
    try:
        async with asyncio.timeout(1.0):
            await get_redis().ping()
    except Exception as exc:
        log.debug("redis_unavailable err=%s", exc)
        return False
    return True
