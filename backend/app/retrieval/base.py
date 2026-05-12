"""Shared retrieval types and cache (de)serialization helpers."""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel


@dataclass(slots=True)
class RetrievedChunk:
    """A chunk returned by a retrieval strategy, with filing provenance and a score."""

    chunk_id: str
    filing_id: str
    ticker: str
    filing_type: str
    filing_date: datetime.date
    section: str | None
    text: str
    score: float
    filing_url: str | None = None


class SearchFilters(BaseModel):
    """Optional metadata filters applied to retrieval queries."""

    ticker: str | None = None
    filing_type: str | None = None
    date_from: datetime.date | None = None
    date_to: datetime.date | None = None


def chunk_to_dict(chunk: RetrievedChunk) -> dict[str, Any]:
    """Serialize a RetrievedChunk to a JSON-safe dict (filing_date as ISO string)."""
    return {
        "chunk_id": chunk.chunk_id,
        "filing_id": chunk.filing_id,
        "ticker": chunk.ticker,
        "filing_type": chunk.filing_type,
        "filing_date": chunk.filing_date.isoformat(),
        "section": chunk.section,
        "text": chunk.text,
        "score": chunk.score,
        "filing_url": chunk.filing_url,
    }


def chunk_from_dict(data: dict[str, Any]) -> RetrievedChunk:
    """Deserialize a dict produced by chunk_to_dict back into a RetrievedChunk."""
    section = data.get("section")
    filing_url = data.get("filing_url")
    return RetrievedChunk(
        chunk_id=str(data["chunk_id"]),
        filing_id=str(data["filing_id"]),
        ticker=str(data["ticker"]),
        filing_type=str(data["filing_type"]),
        filing_date=datetime.date.fromisoformat(str(data["filing_date"])),
        section=str(section) if section is not None else None,
        text=str(data["text"]),
        score=float(data["score"]),
        filing_url=str(filing_url) if filing_url is not None else None,
    )
