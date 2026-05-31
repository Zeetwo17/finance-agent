"""Eval metrics: LLM-as-judge factual accuracy plus citation precision and recall.

Metric definitions
------------------
factual_accuracy
    LLM-as-judge score in [0.0, 1.0] of how factually consistent the actual
    answer is with the expected (ground-truth) answer, judged by the cheap
    model from ``get_llm("cheap")``. Returns ``(0.0, "judge unparseable")``
    when the judge fails to produce valid JSON after two retries.

citation_precision
    Of the citations whose ``verified`` flag is not None (i.e. verification
    produced a verdict), the fraction whose ``verified`` flag is True.
    ``None`` when there are no citations, or when no citation has a verdict.

citation_recall
    Of the factual sentences in the answer (sentences containing a digit or a
    percent sign, after citation markers are stripped), the fraction that
    carry at least one ``[chunk:N]`` citation marker. ``None`` when the answer
    contains no factual sentences.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

from app.llm.base import Message
from app.llm.factory import get_llm

log = logging.getLogger(__name__)

_MARKER_RE = re.compile(r"\[chunk:\d+\]")
# Split on sentence-ending punctuation followed by whitespace; decimals like
# "45.2" and amounts like "$391.0" never have whitespace after the dot, so
# they do not split.
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_FACTUAL_RE = re.compile(r"[0-9%]")
_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)
_BRACE_RE = re.compile(r"\{.*\}", re.DOTALL)

# 1 initial attempt + 2 retries with a reminder.
_MAX_JUDGE_ATTEMPTS = 3

_JUDGE_SYSTEM = (
    "You are a strict factual-accuracy judge for answers about SEC filings. "
    "Compare the ACTUAL answer to the EXPECTED ground-truth answer for the given question. "
    "Score 1.0 when the actual answer is fully consistent with the expected answer, "
    "0.0 when it contradicts it or misses it entirely, with partial credit in between. "
    "Judge factual consistency only — ignore style, length, and citation markers like [chunk:3]. "
    'Respond with STRICT JSON only, no prose and no markdown fences: '
    '{"score": <number between 0.0 and 1.0>, "reasoning": "<one or two sentences>"}'
)

_JUDGE_RETRY_REMINDER = (
    "Your previous reply was not valid JSON. Respond again with ONLY a JSON object exactly "
    'matching {"score": <number between 0.0 and 1.0>, "reasoning": "<string>"} — '
    "no extra text, no markdown fences."
)


def _extract_json(text: str) -> dict[str, Any] | None:
    """Best-effort extraction of a JSON object from raw model output."""
    candidates: list[str] = [text.strip()]
    candidates.extend(match.strip() for match in _FENCE_RE.findall(text))
    brace = _BRACE_RE.search(text)
    if brace:
        candidates.append(brace.group(0))
    for candidate in candidates:
        if not candidate:
            continue
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


async def factual_accuracy(question: str, expected: str, actual: str) -> tuple[float, str]:
    """LLM-as-judge factual accuracy of ``actual`` against ``expected``.

    Returns ``(score, reasoning)`` where score is clamped to [0.0, 1.0].
    Falls back to ``(0.0, "judge unparseable")`` after two failed retries —
    a parse failure is an expected failure mode, not an exception.
    """
    llm = get_llm("cheap")
    user_prompt = (
        f"Question:\n{question}\n\n"
        f"EXPECTED answer (ground truth):\n{expected}\n\n"
        f"ACTUAL answer (to grade):\n{actual}"
    )
    messages: list[Message] = [
        Message(role="system", content=_JUDGE_SYSTEM),
        Message(role="user", content=user_prompt),
    ]

    for attempt in range(_MAX_JUDGE_ATTEMPTS):
        try:
            response = await llm.complete(messages, temperature=0.0, max_tokens=400)
        except Exception:
            log.warning("judge_call_failed attempt=%d", attempt + 1, exc_info=True)
            # Back off on rate-limit errors to let the free-tier RPM window reset.
            await asyncio.sleep(15.0 * (attempt + 1))
            continue

        parsed = _extract_json(response.content)
        if parsed is not None:
            score = parsed.get("score")
            if isinstance(score, int | float) and not isinstance(score, bool):
                reasoning = str(parsed.get("reasoning", ""))
                return (min(max(float(score), 0.0), 1.0), reasoning)

        log.warning(
            "judge_unparseable attempt=%d content=%.200r", attempt + 1, response.content
        )
        messages.append(Message(role="assistant", content=response.content))
        messages.append(Message(role="user", content=_JUDGE_RETRY_REMINDER))

    return (0.0, "judge unparseable")


def citation_precision(citations: list[Any]) -> float | None:
    """Fraction of verified-True citations among citations with a verdict.

    Only citations whose ``verified`` attribute is not None (the verifier
    reached a verdict) count toward the denominator. Returns ``None`` when
    ``citations`` is empty or no citation has a verdict — precision is
    undefined in those cases, not zero.
    """
    if not citations:
        return None
    verdicts = [c for c in citations if getattr(c, "verified", None) is not None]
    if not verdicts:
        return None
    supported = sum(1 for c in verdicts if c.verified is True)
    return supported / len(verdicts)


def citation_recall(answer: str, citations: list[Any]) -> float | None:
    """Fraction of factual sentences that carry at least one citation marker.

    A sentence is *factual* when it contains a digit or a percent sign after
    ``[chunk:N]`` markers are stripped (so the marker's own digits never make
    a sentence factual). A sentence is *cited* when the original sentence
    contains at least one ``[chunk:N]`` marker. Returns ``None`` when the
    answer has no factual sentences — recall is undefined, not zero.

    ``citations`` is accepted for signature symmetry with
    :func:`citation_precision`; recall is computed from the answer text's
    markers directly.
    """
    del citations  # Unused: recall is derived from markers in the answer text.
    sentences = [s for s in _SENTENCE_SPLIT_RE.split(answer) if s.strip()]
    factual = [s for s in sentences if _FACTUAL_RE.search(_MARKER_RE.sub("", s))]
    if not factual:
        return None
    cited = sum(1 for s in factual if _MARKER_RE.search(s))
    return cited / len(factual)
