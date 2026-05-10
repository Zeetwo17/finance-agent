"""Batch embedding for ingestion: paced, retried, and cache-aware."""

from __future__ import annotations

import asyncio
import logging

from app.cache.embeddings import get_cached_embedder
from app.llm.base import EmbeddingClient

log = logging.getLogger(__name__)

BATCH_SIZE = 10
MAX_ATTEMPTS = 5
INITIAL_BACKOFF_S = 5.0
INTER_BATCH_SLEEP_S = 1.5


async def embed_chunks(texts: list[str]) -> list[list[float]]:
    """Embed texts in batches of 100 with pacing and per-batch retries.

    Order of the returned embeddings matches the input order. Each batch is
    retried up to 3 times with exponential backoff; a batch that still fails
    raises, aborting the run.
    """
    if not texts:
        return []

    embedder = get_cached_embedder()
    batches = [texts[i : i + BATCH_SIZE] for i in range(0, len(texts), BATCH_SIZE)]
    total_batches = len(batches)
    out: list[list[float]] = []

    for batch_num, batch in enumerate(batches, start=1):
        embeddings = await _embed_batch_with_retry(embedder, batch, batch_num)
        out.extend(embeddings)
        if batch_num % 10 == 0 or batch_num == total_batches:
            log.info(
                "embed_progress batches=%d/%d texts=%d/%d",
                batch_num,
                total_batches,
                len(out),
                len(texts),
            )
        if batch_num < total_batches:
            await asyncio.sleep(INTER_BATCH_SLEEP_S)
    return out


async def _embed_batch_with_retry(
    embedder: EmbeddingClient,
    batch: list[str],
    batch_num: int,
) -> list[list[float]]:
    delay = INITIAL_BACKOFF_S
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return await embedder.embed_documents(batch)
        except Exception as exc:
            if attempt == MAX_ATTEMPTS:
                log.error(
                    "embed_batch_failed batch=%d attempts=%d err=%s", batch_num, attempt, exc
                )
                raise
            log.warning(
                "embed_batch_retry batch=%d attempt=%d backoff=%.1fs err=%s",
                batch_num,
                attempt,
                delay,
                exc,
            )
            await asyncio.sleep(delay)
            delay *= 2
    raise RuntimeError("unreachable")  # pragma: no cover
