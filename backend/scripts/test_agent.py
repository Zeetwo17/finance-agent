"""Smoke test: run one question through the agent + verification pipeline.

Usage (from the ``backend/`` directory)::

    python -m scripts.test_agent

Creates a ``queries`` row, runs the agent on a fixed question, prints the
full trace, the final answer, and per-citation verification verdicts.
Exit code 1 when the answer comes back empty.
"""

from __future__ import annotations

import asyncio
import json
import sys

from app.agent.loop import run_agent
from app.config import get_settings
from app.db import SessionLocal
from app.models import Query
from app.verification.verifier import verify_answer

QUESTION = "What are Apple's main risk factors in their most recent 10-K?"


async def _on_status(stage: str) -> None:
    print(f"[status] {stage}")


async def _main_async() -> int:
    async with SessionLocal() as session:
        query = Query(question=QUESTION, status="running", git_sha=get_settings().git_sha)
        session.add(query)
        await session.commit()
        print(f"query_id: {query.id}")
        print(f"question: {QUESTION}")

        result = await run_agent(session, QUESTION, query.id, on_status=_on_status)

        print("\n=== Agent trace ===")
        for i, entry in enumerate(result.trace):
            print(f"[{i}] {json.dumps(entry, default=str)}")

        print("\n=== Final answer ===")
        print(result.answer)
        print(
            f"\niterations={result.iterations} "
            f"input_tokens={result.input_tokens} output_tokens={result.output_tokens} "
            f"cost_usd={result.cost_usd:.6f} projected_cost_usd={result.projected_cost_usd:.6f}"
        )

        print("\n=== Verification ===")
        citations = await verify_answer(session, query.id, result.answer, result.chunk_map)
        await session.commit()
        if not citations:
            print("(no citations found in answer)")
        for citation in citations:
            print(
                f"[{citation.marker}] verified={citation.verified} "
                f"claim={citation.claim_text!r}"
            )
            if citation.verification_reasoning:
                print(f"    reasoning: {citation.verification_reasoning}")

    if not result.answer.strip():
        print("FAIL: agent returned an empty answer", file=sys.stderr)
        return 1
    print("\nOK: answer is non-empty")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(_main_async()))
