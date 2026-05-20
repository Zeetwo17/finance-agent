"""Extract [chunk:N] citation markers and their containing claim sentences."""

from __future__ import annotations

import re
from dataclasses import dataclass

# Citation marker, e.g. "[chunk:3]".
_MARKER_RE = re.compile(r"\[chunk:(\d+)\]")

# Sentence boundary: terminal punctuation followed by whitespace and an uppercase
# letter (so decimals like "3.5" and "$1.2B" never split), or any newline run
# (markdown bullets / paragraph breaks are separate claims).
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z])|\n+")

_WHITESPACE_RE = re.compile(r"\s+")
_SPACE_BEFORE_PUNCT_RE = re.compile(r"\s+([.,;:!?])")


@dataclass(slots=True)
class ParsedCitation:
    marker: str        # e.g. "chunk:3"
    label: int
    claim_text: str    # containing sentence, markers stripped


def _split_sentences(answer: str) -> list[str]:
    """Split an answer into sentences/lines; drops empty fragments."""
    parts = _SENTENCE_SPLIT_RE.split(answer)
    return [stripped for part in parts if (stripped := part.strip())]


def _clean_claim(sentence: str) -> str:
    """Strip all citation markers and normalize whitespace in a sentence."""
    claim = _MARKER_RE.sub(" ", sentence)
    claim = _WHITESPACE_RE.sub(" ", claim).strip()
    return _SPACE_BEFORE_PUNCT_RE.sub(r"\1", claim)


def parse_citations(answer: str) -> list[ParsedCitation]:
    """Return one ParsedCitation per [chunk:N] marker occurrence, in document order.

    The claim text is the sentence containing the marker, with every marker
    removed and whitespace collapsed. A sentence carrying multiple markers
    (e.g. "... [chunk:1][chunk:2].") yields one entry per marker, all sharing
    the same claim text.
    """
    citations: list[ParsedCitation] = []
    for sentence in _split_sentences(answer):
        matches = list(_MARKER_RE.finditer(sentence))
        if not matches:
            continue
        claim_text = _clean_claim(sentence)
        for match in matches:
            label = int(match.group(1))
            citations.append(
                ParsedCitation(marker=f"chunk:{label}", label=label, claim_text=claim_text)
            )
    return citations
