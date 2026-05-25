"""Short-TTL cache for hybrid search results, keyed by query + filters.

Values are msgpack-packed lists of plain dicts (serialized RetrievedChunk
data). All functions degrade gracefully when Redis is unavailable: gets
behave as misses, sets become no-ops.
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any, cast

import msgpack

from app.cache.redis_client import get_redis

log = logging.getLogger(__name__)


def make_search_key(query: str, filters: dict[str, Any]) -> str:
    """Deterministic cache key for a search query + filter combination."""
    canonical = json.dumps(
        {"query": query, "filters": filters},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return f"search:{digest}"


async def get_cached_search(key: str) -> list[dict[str, Any]] | None:
    """Return the cached search result for ``key``, or None on miss/error."""
    try:
        raw: bytes | None = await get_redis().get(key)
    except Exception as exc:
        log.debug("search_cache_get_failed key=%s err=%s", key, exc)
        return None
    if raw is None:
        return None
    try:
        value = msgpack.unpackb(raw)
    except Exception as exc:
        log.debug("search_cache_unpack_failed key=%s err=%s", key, exc)
        return None
    if isinstance(value, list):
        return cast(list[dict[str, Any]], value)
    return None


async def set_cached_search(key: str, value: list[dict[str, Any]], ttl: int = 300) -> None:
    """Store a search result under ``key`` with the given TTL (seconds)."""
    try:
        packed = msgpack.packb(value, default=str)
        await get_redis().set(key, packed, ex=ttl)
    except Exception as exc:
        log.debug("search_cache_set_failed key=%s err=%s", key, exc)
