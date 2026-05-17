"""Agent tools: Pydantic arg models, OpenAI function specs, and the tool executor."""

from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, select

from app.models import Chunk, Company, Filing
from app.retrieval.base import RetrievedChunk, SearchFilters
from app.retrieval.hybrid import hybrid_search

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

_EXCERPT_CHARS = 300


class SearchFilingsArgs(BaseModel):
    """Arguments for the search_filings tool."""

    query: str = Field(
        description="Natural-language search query, e.g. 'NVIDIA data center revenue growth'."
    )
    ticker: str | None = Field(
        default=None, description="Restrict results to one company ticker, e.g. 'AAPL'."
    )
    filing_type: str | None = Field(
        default=None, description="Restrict results to one filing type, e.g. '10-K' or '10-Q'."
    )
    k: int = Field(default=8, ge=1, le=20, description="Number of chunks to return.")


class GetFilingArgs(BaseModel):
    """Arguments for the get_filing tool."""

    ticker: str = Field(description="Company ticker, e.g. 'MSFT'.")
    filing_type: str | None = Field(
        default=None, description="Optional filing type filter, e.g. '10-K'."
    )


class GetSectionArgs(BaseModel):
    """Arguments for the get_section tool."""

    ticker: str = Field(description="Company ticker, e.g. 'MSFT'.")
    section: str = Field(
        description="Section name or item number to fetch, e.g. 'Item 1A' or 'Item 7'."
    )
    filing_type: str = Field(
        default="10-K", description="Filing type to pull the section from, e.g. '10-K'."
    )


def _spec(name: str, description: str, model: type[BaseModel]) -> dict[str, Any]:
    """Build one OpenAI function-calling tool spec from a Pydantic model."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": model.model_json_schema(),
        },
    }


def build_tool_specs() -> list[dict[str, Any]]:
    """OpenAI function-calling specs for every tool the agent may invoke."""
    return [
        _spec(
            "search_filings",
            "Hybrid semantic + keyword search over ingested SEC filings. Returns excerpt "
            "objects labeled with a numeric chunk_id; cite any fact drawn from an excerpt "
            "as [chunk:N] using that chunk_id. Supports optional ticker and filing_type "
            "filters to narrow the search.",
            SearchFilingsArgs,
        ),
        _spec(
            "get_filing",
            "List the filings available for a ticker, optionally filtered by filing type. "
            "Returns filing_type, filing_date, accession_number, and url for each filing, "
            "newest first. Returns no document text; use it to discover what is ingested.",
            GetFilingArgs,
        ),
        _spec(
            "get_section",
            "Fetch all chunks of a named section, e.g. 'Item 1A' (risk factors), from the "
            "most recent filing of the given type for a ticker. Returns excerpt objects "
            "labeled with a numeric chunk_id to cite as [chunk:N].",
            GetSectionArgs,
        ),
    ]


class AgentState:
    """Per-query mutable state: chunks the agent has seen, keyed by citation label."""

    def __init__(self) -> None:
        self.chunk_map: dict[int, RetrievedChunk] = {}
        self.next_label: int = 1
        self._label_by_chunk_id: dict[str, int] = {}

    def register(self, chunk: RetrievedChunk) -> int:
        """Assign a citation label to a chunk, reusing the label if already registered."""
        existing = self._label_by_chunk_id.get(chunk.chunk_id)
        if existing is not None:
            return existing
        label = self.next_label
        self.next_label += 1
        self.chunk_map[label] = chunk
        self._label_by_chunk_id[chunk.chunk_id] = label
        return label


def _dumps(value: Any) -> str:
    """Compact JSON serialization for tool results."""
    return json.dumps(value, separators=(",", ":"), default=str)


def _chunk_payload(label: int, chunk: RetrievedChunk) -> dict[str, Any]:
    """Tool-result dict shown to the agent LLM for one retrieved chunk."""
    return {
        "chunk_id": label,
        "section": chunk.section,
        "ticker": chunk.ticker,
        "filing_type": chunk.filing_type,
        "filing_date": chunk.filing_date.isoformat(),
        "excerpt": chunk.text[:_EXCERPT_CHARS],
    }


async def _search_filings(
    parsed: SearchFilingsArgs, session: AsyncSession, state: AgentState
) -> str:
    filters = SearchFilters(ticker=parsed.ticker, filing_type=parsed.filing_type)
    chunks = await hybrid_search(session, parsed.query, k=parsed.k, filters=filters)
    if not chunks:
        return _dumps({"error": f"no results for query {parsed.query!r} with given filters"})
    payload = [_chunk_payload(state.register(chunk), chunk) for chunk in chunks]
    return _dumps(payload)


async def _get_filing(parsed: GetFilingArgs, session: AsyncSession) -> str:
    stmt = (
        select(Filing)
        .join(Company, Filing.company_id == Company.id)
        .where(func.upper(Company.ticker) == parsed.ticker.upper())
        .order_by(Filing.filing_date.desc())
    )
    if parsed.filing_type is not None:
        stmt = stmt.where(func.upper(Filing.filing_type) == parsed.filing_type.upper())
    filings = (await session.execute(stmt)).scalars().all()
    if not filings:
        return _dumps({"error": f"no filings found for ticker {parsed.ticker!r}"})
    payload = [
        {
            "filing_type": filing.filing_type,
            "filing_date": filing.filing_date.isoformat(),
            "accession_number": filing.accession_number,
            "url": filing.url,
        }
        for filing in filings
    ]
    return _dumps(payload)


async def _get_section(parsed: GetSectionArgs, session: AsyncSession, state: AgentState) -> str:
    filing_stmt = (
        select(Filing)
        .join(Company, Filing.company_id == Company.id)
        .where(func.upper(Company.ticker) == parsed.ticker.upper())
        .where(func.upper(Filing.filing_type) == parsed.filing_type.upper())
        .order_by(Filing.filing_date.desc())
        .limit(1)
    )
    filing = (await session.execute(filing_stmt)).scalars().first()
    if filing is None:
        return _dumps(
            {"error": f"no {parsed.filing_type} filing found for ticker {parsed.ticker!r}"}
        )

    chunk_stmt = (
        select(Chunk)
        .where(Chunk.filing_id == filing.id)
        .where(Chunk.section.ilike(f"%{parsed.section}%"))
        .order_by(Chunk.chunk_index)
    )
    chunk_rows = (await session.execute(chunk_stmt)).scalars().all()
    if not chunk_rows:
        return _dumps(
            {
                "error": (
                    f"no chunks matching section {parsed.section!r} in the latest "
                    f"{parsed.filing_type} for {parsed.ticker!r}"
                )
            }
        )

    ticker = parsed.ticker.upper()
    payload: list[dict[str, Any]] = []
    for row in chunk_rows:
        retrieved = RetrievedChunk(
            chunk_id=str(row.id),
            filing_id=str(filing.id),
            ticker=ticker,
            filing_type=filing.filing_type,
            filing_date=filing.filing_date,
            section=row.section,
            text=row.text,
            score=1.0,
            filing_url=filing.url,
        )
        payload.append(_chunk_payload(state.register(retrieved), retrieved))
    return _dumps(payload)


async def execute_tool(
    name: str,
    args: dict[str, Any],
    session: AsyncSession,
    state: AgentState,
) -> str:
    """Validate args against the tool's model, run it, and return a compact JSON string."""
    try:
        if name == "search_filings":
            return await _search_filings(SearchFilingsArgs.model_validate(args), session, state)
        if name == "get_filing":
            return await _get_filing(GetFilingArgs.model_validate(args), session)
        if name == "get_section":
            return await _get_section(GetSectionArgs.model_validate(args), session, state)
    except ValidationError as exc:
        logger.warning("tool %s rejected arguments %r: %s", name, args, exc)
        return _dumps({"error": str(exc)})
    logger.warning("agent requested unknown tool %r", name)
    return _dumps({"error": f"unknown tool {name!r}"})
