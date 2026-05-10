"""Section-aware chunker for SEC filings."""

from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import pairwise

import tiktoken

_ENCODER = tiktoken.get_encoding("cl100k_base")

# Item N or Part N markers seen in 10-K/10-Q/8-K.
_ITEM_RE = re.compile(
    r"(?im)^\s*(item\s+\d+[a-z]?\.?[^\n]{0,120}|part\s+[ivx]+[^\n]{0,80})\s*$"
)

DEFAULT_CHUNK_TOKENS = 800
DEFAULT_OVERLAP_TOKENS = 100


@dataclass(slots=True)
class Chunk:
    text: str
    section: str
    chunk_index: int
    token_count: int


def _count_tokens(text: str) -> int:
    return len(_ENCODER.encode(text))


def _split_into_sections(text: str) -> list[tuple[str, str]]:
    """Return list of (section_header, section_body)."""
    matches = list(_ITEM_RE.finditer(text))
    if not matches:
        return [("preamble", text)]

    sections: list[tuple[str, str]] = []
    if matches[0].start() > 0:
        head = text[: matches[0].start()].strip()
        if head:
            sections.append(("preamble", head))

    for i, m in enumerate(matches):
        header = re.sub(r"\s+", " ", m.group(1)).strip().rstrip(".")
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        if body:
            sections.append((header, body))
    return sections


def _recursive_split(text: str, max_tokens: int, overlap: int) -> list[str]:
    """Recursive character splitter targeted at token budget with overlap."""
    if _count_tokens(text) <= max_tokens:
        return [text]

    separators = ["\n\n", "\n", ". ", " "]
    pieces = _split_by_separator(text, separators, max_tokens)

    # Apply overlap between pieces.
    if overlap <= 0 or len(pieces) < 2:
        return pieces
    overlapped: list[str] = [pieces[0]]
    for prev, curr in pairwise(pieces):
        tail_tokens = _ENCODER.encode(prev)[-overlap:]
        tail = _ENCODER.decode(tail_tokens)
        overlapped.append(tail + " " + curr)
    return overlapped


def _split_by_separator(text: str, separators: list[str], max_tokens: int) -> list[str]:
    if _count_tokens(text) <= max_tokens:
        return [text]
    sep = separators[0] if separators else " "
    parts = text.split(sep) if sep else list(text)

    chunks: list[str] = []
    buf: list[str] = []
    buf_tokens = 0
    for p in parts:
        p_tokens = _count_tokens(p)
        if buf_tokens + p_tokens > max_tokens and buf:
            chunks.append(sep.join(buf))
            buf = [p]
            buf_tokens = p_tokens
        else:
            buf.append(p)
            buf_tokens += p_tokens
    if buf:
        chunks.append(sep.join(buf))

    # Any chunk still over budget gets recursively split with next separator.
    final: list[str] = []
    for c in chunks:
        if _count_tokens(c) <= max_tokens or len(separators) <= 1:
            final.append(c)
        else:
            final.extend(_split_by_separator(c, separators[1:], max_tokens))
    return final


def chunk_filing(
    text: str,
    filing_type: str,
    max_tokens: int = DEFAULT_CHUNK_TOKENS,
    overlap: int = DEFAULT_OVERLAP_TOKENS,
) -> list[Chunk]:
    """Section-aware split. Each chunk is prefixed with its section header."""
    if not text or not text.strip():
        return []

    sections = _split_into_sections(text)
    chunks: list[Chunk] = []
    idx = 0
    for header, body in sections:
        pieces = _recursive_split(body, max_tokens, overlap)
        for piece in pieces:
            prefixed = f"[{filing_type} — {header}]\n{piece.strip()}"
            chunks.append(
                Chunk(
                    text=prefixed,
                    section=header,
                    chunk_index=idx,
                    token_count=_count_tokens(prefixed),
                )
            )
            idx += 1
    return chunks
