"""Dense vector retrieval over pgvector embeddings (cosine distance)."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.embeddings import get_cached_embedder
from app.retrieval.base import RetrievedChunk, SearchFilters

logger = logging.getLogger(__name__)

_BASE_SQL = """
SELECT
    c.id AS chunk_id,
    c.filing_id AS filing_id,
    c.section AS section,
    c.text AS text,
    f.filing_type AS filing_type,
    f.filing_date AS filing_date,
    f.url AS filing_url,
    co.ticker AS ticker,
    1 - (c.embedding <=> CAST(:qvec AS vector)) AS score
FROM chunks c
JOIN filings f ON f.id = c.filing_id
JOIN companies co ON co.id = f.company_id
WHERE c.embedding IS NOT NULL
{filter_clauses}
ORDER BY c.embedding <=> CAST(:qvec AS vector)
LIMIT :k
"""


def _to_pgvector_literal(vector: list[float]) -> str:
    """Render a float list as a pgvector literal, e.g. '[0.1,0.2,0.3]'."""
    return "[" + ",".join(str(v) for v in vector) + "]"


def _filter_sql(filters: SearchFilters | None) -> tuple[str, dict[str, Any]]:
    """Build AND-clauses and bound params for the optional search filters."""
    clauses: list[str] = []
    params: dict[str, Any] = {}
    if filters is None:
        return "", params
    if filters.ticker is not None:
        clauses.append("AND co.ticker = :ticker")
        params["ticker"] = filters.ticker
    if filters.filing_type is not None:
        clauses.append("AND f.filing_type = :ftype")
        params["ftype"] = filters.filing_type
    if filters.date_from is not None:
        clauses.append("AND f.filing_date >= :dfrom")
        params["dfrom"] = filters.date_from
    if filters.date_to is not None:
        clauses.append("AND f.filing_date <= :dto")
        params["dto"] = filters.date_to
    return "\n".join(clauses), params


async def vector_search(
    session: AsyncSession,
    query: str,
    k: int = 10,
    filters: SearchFilters | None = None,
) -> list[RetrievedChunk]:
    """Embed the query and return the k nearest chunks by cosine similarity."""
    embedder = get_cached_embedder()
    query_vector = await embedder.embed_query(query)
    qvec = _to_pgvector_literal(query_vector)

    clause_sql, params = _filter_sql(filters)
    params["qvec"] = qvec
    params["k"] = k

    result = await session.execute(text(_BASE_SQL.format(filter_clauses=clause_sql)), params)
    chunks = [
        RetrievedChunk(
            chunk_id=str(row["chunk_id"]),
            filing_id=str(row["filing_id"]),
            ticker=row["ticker"],
            filing_type=row["filing_type"],
            filing_date=row["filing_date"],
            section=row["section"],
            text=row["text"],
            score=float(row["score"]),
            filing_url=row["filing_url"],
        )
        for row in result.mappings().all()
    ]
    logger.debug("vector_search: %d chunks for query %r", len(chunks), query[:80])
    return chunks
