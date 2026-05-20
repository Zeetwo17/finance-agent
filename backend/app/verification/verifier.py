"""Verify cited claims against source chunks using the cheap verifier model."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.base import Message
from app.llm.factory import get_llm
from app.models import Citation
from app.observability.langfuse_wrapper import observe
from app.retrieval.base import RetrievedChunk
from app.verification.parser import ParsedCitation, parse_citations

logger = logging.getLogger(__name__)

_MAX_CHUNK_CHARS = 2000
_MAX_ATTEMPTS = 3  # one initial attempt + up to 2 retries
_RETRY_REMINDER = "Respond with ONLY the JSON object, no prose."

_SYSTEM_PROMPT = (
    "You are a strict fact-checking assistant. You are given a CLAIM from a research "
    "answer and an EXCERPT from an SEC filing. Decide whether the excerpt supports the "
    "claim. The excerpt supports the claim only if the claim's factual content is stated "
    "in or directly entailed by the excerpt.\n"
    "Respond with ONLY a JSON object, no markdown and no prose outside it, exactly:\n"
    '{"supports": true|false, "reasoning": "<one or two short sentences>"}'
)

_USER_TEMPLATE = (
    "CLAIM:\n{claim}\n\n"
    "EXCERPT:\n{excerpt}\n\n"
    "Does the excerpt support the claim? Respond with ONLY the JSON object."
)


@dataclass(slots=True)
class VerificationResult:
    supports: bool | None
    reasoning: str


def _extract_json(text: str) -> dict[str, object] | None:
    """Extract the first balanced {...} object from text and parse it."""
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    for index in range(start, len(text)):
        char = text[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    parsed = json.loads(text[start : index + 1])
                except json.JSONDecodeError:
                    return None
                return parsed if isinstance(parsed, dict) else None
    return None


def _coerce_supports(value: object) -> bool | None:
    """Coerce the model's 'supports' field to a bool; None when invalid."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered == "true":
            return True
        if lowered == "false":
            return False
    return None


@observe("verify_citation")
async def verify_citation(claim: str, chunk_text: str) -> VerificationResult:
    """Ask the cheap model whether chunk_text supports claim. Never raises for
    expected failures: unparseable output after retries yields supports=None."""
    llm = get_llm("cheap")
    excerpt = chunk_text[:_MAX_CHUNK_CHARS]
    messages: list[Message] = [
        Message(role="system", content=_SYSTEM_PROMPT),
        Message(role="user", content=_USER_TEMPLATE.format(claim=claim, excerpt=excerpt)),
    ]

    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            response = await llm.complete(messages, temperature=0.0)
        except Exception:
            logger.warning(
                "verify_citation: LLM call failed (attempt %d/%d)",
                attempt,
                _MAX_ATTEMPTS,
                exc_info=True,
            )
            continue

        data = _extract_json(response.content)
        if data is not None:
            supports = _coerce_supports(data.get("supports"))
            if supports is not None:
                reasoning = str(data.get("reasoning", "")).strip()
                return VerificationResult(supports=supports, reasoning=reasoning)

        logger.warning(
            "verify_citation: unparseable verifier output (attempt %d/%d): %.200s",
            attempt,
            _MAX_ATTEMPTS,
            response.content,
        )
        messages.append(Message(role="assistant", content=response.content))
        messages.append(Message(role="user", content=_RETRY_REMINDER))

    return VerificationResult(supports=None, reasoning="verifier output unparseable")


async def verify_answer(
    session: AsyncSession,
    query_id: uuid.UUID,
    answer: str,
    chunk_map: dict[int, RetrievedChunk],
) -> list[Citation]:
    """Verify every [chunk:N] citation in answer against its retrieved chunk.

    Markers whose label is not in chunk_map are logged and skipped (no chunk row
    to attach the citation to). Known labels are verified concurrently; resulting
    Citation rows are added to the session, flushed, and returned.
    """
    parsed = parse_citations(answer)
    known: list[ParsedCitation] = []
    for citation in parsed:
        if citation.label not in chunk_map:
            logger.warning(
                "verify_answer: unknown chunk label %d (marker %r) for query %s; skipping",
                citation.label,
                citation.marker,
                query_id,
            )
        else:
            known.append(citation)

    if not known:
        return []

    results = await asyncio.gather(
        *(verify_citation(c.claim_text, chunk_map[c.label].text) for c in known)
    )

    rows: list[Citation] = []
    for citation, result in zip(known, results, strict=True):
        chunk = chunk_map[citation.label]
        rows.append(
            Citation(
                query_id=query_id,
                chunk_id=uuid.UUID(chunk.chunk_id),
                claim_text=citation.claim_text,
                marker=citation.marker,
                verified=result.supports,
                verification_reasoning=result.reasoning,
            )
        )

    session.add_all(rows)
    await session.flush()
    return rows
