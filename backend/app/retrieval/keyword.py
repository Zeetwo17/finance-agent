"""BM25-style keyword retrieval using Postgres full-text search over text_tsv."""

from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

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
    ts_rank_cd(c.text_tsv, plainto_tsquery('english', :q)) AS score
FROM chunks c
JOIN filings f ON f.id = c.filing_id
JOIN companies co ON co.id = f.company_id
WHERE c.text_tsv @@ plainto_tsquery('english', :q)
{filter_clauses}
ORDER BY ts_rank_cd(c.text_tsv, plainto_tsquery('english', :q)) DESC
LIMIT :k
"""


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


async def bm25_search(
    session: AsyncSession,
    query: str,
    k: int = 10,
    filters: SearchFilters | None = None,
) -> list[RetrievedChunk]:
    """Return the top k chunks ranked by full-text relevance to the query."""
    clause_sql, params = _filter_sql(filters)
    params["q"] = query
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
    logger.debug("bm25_search: %d chunks for query %r", len(chunks), query[:80])
    return chunks
