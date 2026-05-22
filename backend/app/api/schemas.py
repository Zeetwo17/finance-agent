"""Pydantic v2 request/response models for the public API."""

from __future__ import annotations

import datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field


def _stringify(value: object) -> object:
    """Coerce UUIDs (and anything stringable) to ``str``; pass ``None`` through."""
    if value is None:
        return value
    return str(value)


UUIDStr = Annotated[str, BeforeValidator(_stringify)]
"""A string field that accepts ``uuid.UUID`` inputs and stores them as str."""


class QueryRequest(BaseModel):
    """Body for ``POST /api/query``."""

    question: str = Field(min_length=1, max_length=2000)


class CitationOut(BaseModel):
    """A verified (or unverifiable) citation attached to an answer."""

    model_config = ConfigDict(from_attributes=True)

    id: UUIDStr
    marker: str
    chunk_id: UUIDStr
    claim_text: str
    verified: bool | None
    verification_reasoning: str | None
    section: str | None = None
    ticker: str | None = None
    filing_type: str | None = None
    filing_date: str | None = None


class QueryOut(BaseModel):
    """A persisted query with its citations."""

    model_config = ConfigDict(from_attributes=True)

    id: UUIDStr
    question: str
    answer: str | None
    status: str
    cost_usd: float
    projected_cost_usd: float
    input_tokens: int
    output_tokens: int
    latency_ms: int | None
    iterations: int | None
    created_at: datetime.datetime
    citations: list[CitationOut]


class CompanyOut(BaseModel):
    """A company with the number of filings ingested for it."""

    model_config = ConfigDict(from_attributes=True)

    id: UUIDStr
    ticker: str
    name: str
    industry: str | None
    filing_count: int


class FilingOut(BaseModel):
    """A single SEC filing."""

    model_config = ConfigDict(from_attributes=True)

    id: UUIDStr
    filing_type: str
    filing_date: datetime.date
    period_end: datetime.date | None
    accession_number: str
    url: str | None


class ChunkOut(BaseModel):
    """A filing chunk with its parent filing and company ticker."""

    model_config = ConfigDict(from_attributes=True)

    id: UUIDStr
    section: str | None
    chunk_index: int
    text: str
    token_count: int
    filing: FilingOut
    ticker: str


class EvalRunOut(BaseModel):
    """Aggregate metrics for one eval run."""

    model_config = ConfigDict(from_attributes=True)

    id: UUIDStr
    git_sha: str
    total_questions: int
    factual_accuracy: float | None
    citation_precision: float | None
    citation_recall: float | None
    total_cost_usd: float
    avg_latency_ms: int | None
    created_at: datetime.datetime
