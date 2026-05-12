"""End-to-end ingestion: EDGAR fetch -> chunk -> embed -> persist.

Batch path, not a request path: uses SessionLocal directly and commits per
filing so a crash mid-company loses at most one filing's work. The sync
edgartools fetch runs in a worker thread.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import SessionLocal
from app.ingestion.chunker import chunk_filing
from app.ingestion.edgar import FetchedFiling, fetch_filings
from app.ingestion.embedder import embed_chunks
from app.models import Chunk, Company, Filing

log = logging.getLogger(__name__)


@dataclass
class IngestStats:
    ticker: str
    filings_ingested: int = 0
    filings_skipped: int = 0
    chunks_ingested: int = 0


async def ingest_company(ticker: str) -> IngestStats:
    """Fetch, chunk, embed, and persist recent filings for one ticker.

    Each filing gets its own DB session to avoid greenlet_spawn errors
    caused by long-lived async sessions going stale over extended runs.
    """
    ticker = ticker.upper()
    stats = IngestStats(ticker=ticker)

    fetched = await asyncio.to_thread(fetch_filings, ticker)
    if not fetched:
        log.warning("ingest_no_filings ticker=%s", ticker)
        return stats

    # Upsert company in its own session; capture the id for later use.
    async with SessionLocal() as session:
        company = await _upsert_company(session, fetched[0])
        company_id = company.id

    seen_accessions: set[str] = set()
    for filing in fetched:
        if not filing.accession_number or filing.accession_number in seen_accessions:
            stats.filings_skipped += 1
            continue
        seen_accessions.add(filing.accession_number)

        # Fresh session per filing — prevents connection staleness.
        async with SessionLocal() as session:
            existing = await session.scalar(
                select(Filing.id).where(Filing.accession_number == filing.accession_number)
            )
            if existing is not None:
                log.info(
                    "ingest_skip_existing ticker=%s accession=%s",
                    ticker,
                    filing.accession_number,
                )
                stats.filings_skipped += 1
                continue

            try:
                n_chunks = await _ingest_filing(session, company_id, filing)
            except Exception as exc:
                await session.rollback()
                log.error(
                    "ingest_filing_failed ticker=%s accession=%s err=%s",
                    ticker,
                    filing.accession_number,
                    exc,
                )
                continue

            stats.filings_ingested += 1
            stats.chunks_ingested += n_chunks

    log.info(
        "ingest_done ticker=%s ingested=%d skipped=%d chunks=%d",
        ticker,
        stats.filings_ingested,
        stats.filings_skipped,
        stats.chunks_ingested,
    )
    return stats


async def _upsert_company(session: AsyncSession, fetched: FetchedFiling) -> Company:
    """Find or create the Company row for this ticker; refresh name/cik."""
    company = await session.scalar(select(Company).where(Company.ticker == fetched.ticker))
    if company is None:
        company = Company(ticker=fetched.ticker, name=fetched.company_name, cik=fetched.cik)
        session.add(company)
    else:
        company.name = fetched.company_name
        if fetched.cik:
            company.cik = fetched.cik
    await session.commit()
    return company


async def _ingest_filing(
    session: AsyncSession,
    company_id: int,
    fetched: FetchedFiling,
) -> int:
    """Chunk, embed, and persist one filing. Commits on success."""
    raw_sha = hashlib.sha256(fetched.text.encode("utf-8")).hexdigest()
    pieces = chunk_filing(fetched.text, fetched.filing_type)

    texts = [p.text for p in pieces]
    embeddings = await embed_chunks(texts)

    filing_row = Filing(
        company_id=company_id,
        filing_type=fetched.filing_type,
        filing_date=fetched.filing_date,
        period_end=fetched.period_end,
        accession_number=fetched.accession_number,
        url=fetched.url,
        raw_text_sha256=raw_sha,
    )
    session.add(filing_row)
    await session.flush()

    chunk_rows = [
        Chunk(
            filing_id=filing_row.id,
            section=piece.section,
            chunk_index=piece.chunk_index,
            text=piece.text,
            token_count=piece.token_count,
            embedding=embedding,
        )
        for piece, embedding in zip(pieces, embeddings, strict=True)
    ]
    session.add_all(chunk_rows)
    await session.commit()

    log.info(
        "ingest_filing ticker=%s type=%s accession=%s chunks=%d",
        fetched.ticker,
        fetched.filing_type,
        fetched.accession_number,
        len(chunk_rows),
    )
    return len(chunk_rows)
