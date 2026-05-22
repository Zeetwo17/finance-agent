"""Public API endpoints: SSE query streaming plus REST read endpoints.

Mounted under ``/api`` by ``app.main`` — the router itself carries no prefix.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.agent.loop import AgentResult, run_agent
from app.api.schemas import (
    ChunkOut,
    CitationOut,
    CompanyOut,
    EvalRunOut,
    FilingOut,
    QueryOut,
    QueryRequest,
)
from app.config import get_settings
from app.db import SessionLocal, get_session
from app.models import Chunk, Citation, Company, EvalRun, Filing, Query
from app.retrieval.base import RetrievedChunk
from app.verification.verifier import verify_answer

log = logging.getLogger(__name__)

router = APIRouter()

# FastAPI dependency injected via Annotated metadata (keeps Depends() out of
# argument defaults, which ruff's B008 flags).
SessionDep = Annotated[AsyncSession, Depends(get_session)]

_TOKEN_SLICE_CHARS = 24

_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",
}


def _sse(event: str, data: dict[str, Any]) -> str:
    """Format one SSE frame: ``event: {name}\\ndata: {json}\\n\\n``."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _label_from_marker(marker: str) -> int | None:
    """Extract the integer label from a marker like ``chunk:3``."""
    try:
        return int(marker.rsplit(":", 1)[-1])
    except ValueError:
        return None


def _citation_event(citation: Citation, chunk_map: dict[int, RetrievedChunk]) -> dict[str, Any]:
    """Build the SSE ``citation`` payload, enriched with chunk metadata."""
    label = _label_from_marker(citation.marker)
    chunk = chunk_map.get(label) if label is not None else None
    return {
        "marker": citation.marker,
        "chunk_id": str(citation.chunk_id),
        "claim_text": citation.claim_text,
        "verified": citation.verified,
        "section": chunk.section if chunk is not None else None,
        "ticker": chunk.ticker if chunk is not None else "",
        "filing_type": chunk.filing_type if chunk is not None else "",
        "filing_date": chunk.filing_date.isoformat() if chunk is not None else "",
        "url": chunk.filing_url if chunk is not None else None,
    }


async def _mark_query_failed(query_id: uuid.UUID) -> None:
    """Best-effort: flip the Query row to failed in a fresh session."""
    try:
        async with SessionLocal() as session:
            db_query = await session.get(Query, query_id)
            if db_query is not None:
                db_query.status = "failed"
                await session.commit()
    except Exception:
        log.exception("could not mark query failed (query_id=%s)", query_id)


async def _query_event_stream(question: str) -> AsyncIterator[str]:
    """SSE generator for ``POST /api/query``.

    Owns its DB sessions explicitly: the request-scoped ``get_session``
    dependency is torn down once the response starts streaming, so we open
    sessions with ``async with SessionLocal()`` inside the generator.
    """
    started = time.perf_counter()
    settings = get_settings()
    query_id: uuid.UUID | None = None
    try:
        async with SessionLocal() as session:
            # (a) Create the Query row up front so its id exists for tracing.
            query = Query(question=question, status="running")
            session.add(query)
            await session.commit()
            query_id = query.id
            yield _sse("status", {"stage": "starting"})

            # (b) Run the agent, interleaving its status updates into the
            # stream via a queue (a None sentinel marks agent completion).
            status_queue: asyncio.Queue[str | None] = asyncio.Queue()

            async def _on_status(stage: str) -> None:
                await status_queue.put(stage)

            async def _run() -> AgentResult:
                try:
                    return await run_agent(session, question, query.id, on_status=_on_status)
                finally:
                    await status_queue.put(None)

            agent_task = asyncio.create_task(_run())
            while True:
                stage = await status_queue.get()
                if stage is None:
                    break
                yield _sse("status", {"stage": stage})
            result = await agent_task  # re-raises any agent exception

            # (c) Stream the answer as token events. True LLM-level token
            # streaming (forwarding provider deltas as they arrive) is a
            # documented future improvement; for now we slice the final
            # answer into small chunks.
            answer = result.answer
            for i in range(0, len(answer), _TOKEN_SLICE_CHARS):
                yield _sse("token", {"text": answer[i : i + _TOKEN_SLICE_CHARS]})
                await asyncio.sleep(0)

            # (d) Verify citations and emit each one enriched with metadata.
            yield _sse("status", {"stage": "verifying citations"})
            citations = await verify_answer(session, query.id, answer, result.chunk_map)
            for citation in citations:
                yield _sse("citation", _citation_event(citation, result.chunk_map))

            # (e) Persist final stats on the Query row.
            latency_ms = int((time.perf_counter() - started) * 1000)
            query.answer = answer
            query.agent_trace = {"trace": result.trace}
            query.input_tokens = result.input_tokens
            query.output_tokens = result.output_tokens
            query.cost_usd = result.cost_usd
            query.projected_cost_usd = result.projected_cost_usd
            query.latency_ms = latency_ms
            query.iterations = result.iterations
            query.status = "done"
            query.git_sha = settings.git_sha
            await session.commit()

            yield _sse(
                "done",
                {
                    "query_id": str(query.id),
                    "latency_ms": latency_ms,
                    "cost_usd": float(result.cost_usd),
                    "projected_cost_usd": float(result.projected_cost_usd),
                    "iterations": result.iterations,
                },
            )
    except Exception as exc:
        log.exception("query stream failed (query_id=%s)", query_id)
        yield _sse("error", {"message": str(exc)})
        if query_id is not None:
            await _mark_query_failed(query_id)


@router.post("/query")
async def post_query(payload: QueryRequest) -> StreamingResponse:
    """Answer a question; streams status/token/citation/done SSE events."""
    return StreamingResponse(
        _query_event_stream(payload.question),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )


async def _chunk_metadata(
    session: AsyncSession, chunk_ids: list[uuid.UUID]
) -> dict[uuid.UUID, tuple[str | None, str, str, date]]:
    """Map chunk id -> (section, ticker, filing_type, filing_date)."""
    if not chunk_ids:
        return {}
    rows = await session.execute(
        select(Chunk.id, Chunk.section, Company.ticker, Filing.filing_type, Filing.filing_date)
        .join(Filing, Chunk.filing_id == Filing.id)
        .join(Company, Filing.company_id == Company.id)
        .where(Chunk.id.in_(chunk_ids))
    )
    return {row[0]: (row[1], row[2], row[3], row[4]) for row in rows.all()}


@router.get("/queries/{query_id}", response_model=QueryOut)
async def get_query(
    query_id: uuid.UUID,
    session: SessionDep,
) -> QueryOut:
    """Fetch a persisted query with its citations, enriched with metadata."""
    stmt = select(Query).options(selectinload(Query.citations)).where(Query.id == query_id)
    query = (await session.execute(stmt)).scalar_one_or_none()
    if query is None:
        raise HTTPException(status_code=404, detail="Query not found")

    meta = await _chunk_metadata(session, [c.chunk_id for c in query.citations])
    citations: list[CitationOut] = []
    for c in query.citations:
        section: str | None = None
        ticker: str | None = None
        filing_type: str | None = None
        filing_date: str | None = None
        row_meta = meta.get(c.chunk_id)
        if row_meta is not None:
            section, ticker, filing_type, fdate = row_meta
            filing_date = fdate.isoformat()
        citations.append(
            CitationOut(
                id=str(c.id),
                marker=c.marker,
                chunk_id=str(c.chunk_id),
                claim_text=c.claim_text,
                verified=c.verified,
                verification_reasoning=c.verification_reasoning,
                section=section,
                ticker=ticker,
                filing_type=filing_type,
                filing_date=filing_date,
            )
        )
    return QueryOut(
        id=str(query.id),
        question=query.question,
        answer=query.answer,
        status=query.status,
        cost_usd=float(query.cost_usd),
        projected_cost_usd=float(query.projected_cost_usd),
        input_tokens=query.input_tokens,
        output_tokens=query.output_tokens,
        latency_ms=query.latency_ms,
        iterations=query.iterations,
        created_at=query.created_at,
        citations=citations,
    )


@router.get("/companies", response_model=list[CompanyOut])
async def list_companies(
    session: SessionDep,
) -> list[CompanyOut]:
    """All companies with their ingested filing counts."""
    rows = await session.execute(
        select(Company.id, Company.ticker, Company.name, Company.industry, func.count(Filing.id))
        .outerjoin(Filing, Filing.company_id == Company.id)
        .group_by(Company.id, Company.ticker, Company.name, Company.industry)
        .order_by(Company.ticker)
    )
    return [
        CompanyOut(
            id=str(row[0]),
            ticker=row[1],
            name=row[2],
            industry=row[3],
            filing_count=int(row[4]),
        )
        for row in rows.all()
    ]


@router.get("/filings", response_model=list[FilingOut])
async def list_filings(
    ticker: str,
    session: SessionDep,
) -> list[FilingOut]:
    """Filings for a ticker, newest first. 404 if the ticker is unknown."""
    company = (
        await session.execute(select(Company).where(func.upper(Company.ticker) == ticker.upper()))
    ).scalar_one_or_none()
    if company is None:
        raise HTTPException(status_code=404, detail=f"Unknown ticker: {ticker}")

    filings = (
        (
            await session.execute(
                select(Filing)
                .where(Filing.company_id == company.id)
                .order_by(Filing.filing_date.desc())
            )
        )
        .scalars()
        .all()
    )
    return [
        FilingOut(
            id=str(f.id),
            filing_type=f.filing_type,
            filing_date=f.filing_date,
            period_end=f.period_end,
            accession_number=f.accession_number,
            url=f.url,
        )
        for f in filings
    ]


@router.get("/chunks/{chunk_id}", response_model=ChunkOut)
async def get_chunk(
    chunk_id: uuid.UUID,
    session: SessionDep,
) -> ChunkOut:
    """A single chunk with its parent filing and company ticker."""
    stmt = (
        select(Chunk)
        .options(joinedload(Chunk.filing).joinedload(Filing.company))
        .where(Chunk.id == chunk_id)
    )
    chunk = (await session.execute(stmt)).scalar_one_or_none()
    if chunk is None:
        raise HTTPException(status_code=404, detail="Chunk not found")

    filing = chunk.filing
    return ChunkOut(
        id=str(chunk.id),
        section=chunk.section,
        chunk_index=chunk.chunk_index,
        text=chunk.text,
        token_count=chunk.token_count,
        filing=FilingOut(
            id=str(filing.id),
            filing_type=filing.filing_type,
            filing_date=filing.filing_date,
            period_end=filing.period_end,
            accession_number=filing.accession_number,
            url=filing.url,
        ),
        ticker=filing.company.ticker,
    )


@router.get("/eval/latest", response_model=EvalRunOut)
async def latest_eval_run(
    session: SessionDep,
) -> EvalRunOut:
    """Most recent eval run. 404 if none recorded yet."""
    run = (
        await session.execute(select(EvalRun).order_by(EvalRun.created_at.desc()).limit(1))
    ).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=404, detail="No eval runs recorded")
    return EvalRunOut(
        id=str(run.id),
        git_sha=run.git_sha,
        total_questions=run.total_questions,
        factual_accuracy=(
            float(run.factual_accuracy) if run.factual_accuracy is not None else None
        ),
        citation_precision=(
            float(run.citation_precision) if run.citation_precision is not None else None
        ),
        citation_recall=(
            float(run.citation_recall) if run.citation_recall is not None else None
        ),
        total_cost_usd=float(run.total_cost_usd),
        avg_latency_ms=run.avg_latency_ms,
        created_at=run.created_at,
    )
