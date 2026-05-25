"""Redis-backed embedding cache wrapping any EmbeddingClient.

Document embeddings are keyed ``embed:{sha256(text)}``; query embeddings are
namespaced separately (``embed:query:{sha256(text)}``) because RETRIEVAL_QUERY
task-type vectors differ from document vectors for the same text. Values are
msgpack-packed ``list[float]`` with a 30-day TTL. If Redis is unavailable the
wrapper degrades to a plain passthrough and logs a warning once.
"""

from __future__ import annotations

import hashlib
import logging
from functools import lru_cache
from typing import cast

import msgpack

from app.cache.redis_client import get_redis
from app.llm.base import EmbeddingClient
from app.llm.factory import get_embedder

log = logging.getLogger(__name__)

_TTL_SECONDS = 30 * 24 * 60 * 60  # 30 days


def _doc_key(text: str) -> str:
    return f"embed:{hashlib.sha256(text.encode('utf-8')).hexdigest()}"


def _query_key(text: str) -> str:
    return f"embed:query:{hashlib.sha256(text.encode('utf-8')).hexdigest()}"


def _unpack_vector(raw: bytes) -> list[float] | None:
    try:
        value = msgpack.unpackb(raw)
    except Exception:
        return None
    if isinstance(value, list):
        return cast(list[float], value)
    return None


class CachedEmbedder(EmbeddingClient):
    """Caches embeddings in Redis; delegates misses to the inner client."""

    def __init__(self, inner: EmbeddingClient) -> None:
        self._inner = inner
        self.dimension = inner.dimension
        self._warned = False

    def _warn_once(self, exc: Exception) -> None:
        if not self._warned:
            log.warning("embedding_cache_unavailable err=%s — passthrough mode", exc)
            self._warned = True

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        keys = [_doc_key(t) for t in texts]
        try:
            client = get_redis()
            cached: list[bytes | None] = await client.mget(keys)
        except Exception as exc:
            self._warn_once(exc)
            return await self._inner.embed_documents(texts)

        results: list[list[float] | None] = [
            _unpack_vector(raw) if raw is not None else None for raw in cached
        ]

        miss_indices = [i for i, r in enumerate(results) if r is None]
        if miss_indices:
            miss_texts = [texts[i] for i in miss_indices]
            embeddings = await self._inner.embed_documents(miss_texts)
            for i, emb in zip(miss_indices, embeddings, strict=True):
                results[i] = emb
            try:
                pipe = client.pipeline()
                for i, emb in zip(miss_indices, embeddings, strict=True):
                    pipe.set(keys[i], msgpack.packb(emb), ex=_TTL_SECONDS)
                await pipe.execute()
            except Exception as exc:
                self._warn_once(exc)

        final: list[list[float]] = []
        for r in results:
            if r is None:  # defensive — every slot is filled above
                raise RuntimeError("embedding cache invariant violated")
            final.append(r)
        return final

    async def embed_query(self, text: str) -> list[float]:
        key = _query_key(text)
        try:
            client = get_redis()
            raw: bytes | None = await client.get(key)
        except Exception as exc:
            self._warn_once(exc)
            return await self._inner.embed_query(text)

        if raw is not None:
            cached = _unpack_vector(raw)
            if cached is not None:
                return cached

        embedding = await self._inner.embed_query(text)
        try:
            await client.set(key, msgpack.packb(embedding), ex=_TTL_SECONDS)
        except Exception as exc:
            self._warn_once(exc)
        return embedding


@lru_cache(maxsize=1)
def get_cached_embedder() -> EmbeddingClient:
    """Process-wide cached embedder wrapping the configured provider."""
    return CachedEmbedder(get_embedder())
