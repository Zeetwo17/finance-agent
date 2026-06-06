"""Unit tests for Reciprocal Rank Fusion merging in app.retrieval.hybrid.

Pure in-memory tests over hand-built RetrievedChunk lists — no database.
"""

from __future__ import annotations

import datetime
from typing import Any, cast

from app.retrieval.base import RetrievedChunk
from app.retrieval.hybrid import rrf_merge


def _chunk(chunk_id: str, score: float = 0.0) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=chunk_id,
        filing_id="filing-1",
        ticker="AAPL",
        filing_type="10-K",
        filing_date=datetime.date(2024, 11, 1),
        section="Item 1A. Risk Factors",
        text=f"chunk body {chunk_id}",
        score=score,
    )


def _merge(
    vector: list[RetrievedChunk], keyword: list[RetrievedChunk], k: int
) -> list[RetrievedChunk]:
    """Invoke rrf_merge, tolerating either (vector, keyword) or list-of-lists shape."""
    fn: Any = rrf_merge
    try:
        result = fn(vector, keyword, k=k)
    except TypeError:
        result = fn([vector, keyword], k=k)
    return cast("list[RetrievedChunk]", result)


def test_overlapping_ids_fuse_scores_and_rank_higher() -> None:
    vector = [_chunk("a", 0.9), _chunk("b", 0.8), _chunk("c", 0.7)]
    keyword = [_chunk("b", 5.0), _chunk("d", 4.0), _chunk("e", 3.0)]

    merged = _merge(vector, keyword, k=10)

    ids = [c.chunk_id for c in merged]
    assert len(ids) == len(set(ids)), "merged results must deduplicate chunk ids"
    assert set(ids) == {"a", "b", "c", "d", "e"}

    # "b" appears in both lists (rank 2 in vector, rank 1 in keyword), so its
    # fused RRF score must beat every single-list chunk — including "a", the
    # top vector hit.
    assert ids[0] == "b"
    by_id = {c.chunk_id: c for c in merged}
    assert by_id["b"].score > by_id["a"].score

    # Results come back sorted by fused score, descending.
    scores = [c.score for c in merged]
    assert scores == sorted(scores, reverse=True)


def test_result_length_capped_at_k() -> None:
    vector = [_chunk(f"v{i}") for i in range(5)]
    keyword = [_chunk(f"w{i}") for i in range(5)]

    merged = _merge(vector, keyword, k=4)
    assert len(merged) == 4


def test_disjoint_lists_interleave_by_rank() -> None:
    vector = [_chunk("v0"), _chunk("v1")]
    keyword = [_chunk("w0"), _chunk("w1")]

    merged = _merge(vector, keyword, k=10)
    assert len(merged) == 4
    # Rank-1 entries from each list must outrank both rank-2 entries.
    top_two = {merged[0].chunk_id, merged[1].chunk_id}
    assert top_two == {"v0", "w0"}
