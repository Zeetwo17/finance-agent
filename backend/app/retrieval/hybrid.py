"""Hybrid retrieval: vector + BM25 merged with Reciprocal Rank Fusion, Redis-cached."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.retrieval import get_cached_search, make_search_key, set_cached_search
from app.observability.langfuse_wrapper import observe
from app.retrieval.base import RetrievedChunk, SearchFilters, chunk_from_dict, chunk_to_dict
from app.retrieval.keyword import bm25_search
from app.retrieval.vector import vector_search

logger = logging.getLogger(__name__)

DEFAULT_RRF_K = 60


def rrf_merge(
    result_lists: list[list[RetrievedChunk]],
    k: int,
    rrf_k: int = DEFAULT_RRF_K,
) -> list[RetrievedChunk]:
    """Merge ranked result lists with Reciprocal Rank Fusion.

    Each chunk's fused score is the sum over lists of 1 / (rrf_k + rank), with
    rank starting at 1. Duplicates (by chunk_id) are collapsed, keeping the
    chunk object from the first list that contained it. The returned chunks
    have .score set to the fused score, sorted descending, truncated to k.
    """
    fused_scores: dict[str, float] = {}
    by_id: dict[str, RetrievedChunk] = {}
    for results in result_lists:
        for rank, chunk in enumerate(results, start=1):
            fused_scores[chunk.chunk_id] = fused_scores.get(chunk.chunk_id, 0.0) + 1.0 / (
                rrf_k + rank
            )
            if chunk.chunk_id not in by_id:
                by_id[chunk.chunk_id] = chunk

    merged = sorted(by_id.values(), key=lambda c: fused_scores[c.chunk_id], reverse=True)[:k]
    for chunk in merged:
        chunk.score = fused_scores[chunk.chunk_id]
    return merged


@observe("hybrid_search")
async def hybrid_search(
    session: AsyncSession,
    query: str,
    k: int = 10,
    filters: SearchFilters | None = None,
) -> list[RetrievedChunk]:
    """Run vector and BM25 search in parallel, fuse with RRF, and cache the result."""
    filter_dict: dict[str, Any] = filters.model_dump(mode="json") if filters else {}
    key = make_search_key(query, filter_dict)

    cached = await get_cached_search(key)
    if cached is not None:
        logger.debug("hybrid_search: cache hit (%s)", key)
        return [chunk_from_dict(d) for d in cached]

    vector_results, keyword_results = await asyncio.gather(
        vector_search(session, query, k=k * 2, filters=filters),
        bm25_search(session, query, k=k * 2, filters=filters),
    )
    merged = rrf_merge([vector_results, keyword_results], k=k)
    await set_cached_search(key, [chunk_to_dict(c) for c in merged])
    logger.debug(
        "hybrid_search: %d vector + %d keyword -> %d fused chunks",
        len(vector_results),
        len(keyword_results),
        len(merged),
    )
    return merged
