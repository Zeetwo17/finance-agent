"""Tests for the section-aware filing chunker."""

from __future__ import annotations

import pytest

from app.ingestion.chunker import (
    DEFAULT_CHUNK_TOKENS,
    DEFAULT_OVERLAP_TOKENS,
    Chunk,
    chunk_filing,
)

# Token allowance for the "[10-K — <section>]\n" prefix added after splitting.
_HEADER_ALLOWANCE = 25


def _long_body(topic: str, sentences: int = 200) -> str:
    return " ".join(
        f"The company {topic} disclosure number {i} describes operations, revenue drivers, "
        "competitive dynamics, supply chain considerations, and regulatory obligations "
        "in considerable detail."
        for i in range(sentences)
    )


def _build_filing() -> str:
    return (
        "Item 1. Business\n"
        + _long_body("business")
        + "\n\nItem 1A. Risk Factors\n"
        + _long_body("risk factor")
    )


@pytest.fixture(scope="module")
def chunks() -> list[Chunk]:
    return chunk_filing(_build_filing(), "10-K")


def test_sections_detected(chunks: list[Chunk]) -> None:
    sections = {c.section for c in chunks}
    assert sections == {"Item 1. Business", "Item 1A. Risk Factors"}


def test_long_sections_split_into_multiple_chunks(chunks: list[Chunk]) -> None:
    business = [c for c in chunks if c.section == "Item 1. Business"]
    risk = [c for c in chunks if c.section == "Item 1A. Risk Factors"]
    assert len(business) > 1
    assert len(risk) > 1


def test_chunk_token_budget(chunks: list[Chunk]) -> None:
    # Pieces are split at DEFAULT_CHUNK_TOKENS, then up to DEFAULT_OVERLAP_TOKENS
    # of the previous piece is prepended, then the section header prefix is added.
    limit = DEFAULT_CHUNK_TOKENS + DEFAULT_OVERLAP_TOKENS + _HEADER_ALLOWANCE
    assert chunks
    for chunk in chunks:
        assert chunk.token_count <= limit, (
            f"chunk {chunk.chunk_index} has {chunk.token_count} tokens (limit {limit})"
        )


def test_chunk_text_prefixed_with_filing_type_and_section(chunks: list[Chunk]) -> None:
    for chunk in chunks:
        assert chunk.text.startswith("[10-K — Item"), chunk.text[:60]


def test_chunk_index_strictly_increasing(chunks: list[Chunk]) -> None:
    indexes = [c.chunk_index for c in chunks]
    assert indexes == list(range(len(chunks)))
