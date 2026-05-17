"""Hand-rolled agent loop: plan, call tools, and produce a cited final answer."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from app.agent.prompts import FINAL_ANSWER_REMINDER, SYSTEM_PROMPT
from app.agent.tools import AgentState, build_tool_specs, execute_tool
from app.cache.llm import maybe_cached_complete
from app.llm.base import Message
from app.llm.factory import get_llm
from app.observability.langfuse_wrapper import observe

if TYPE_CHECKING:
    import uuid
    from collections.abc import Awaitable, Callable

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.retrieval.base import RetrievedChunk

logger = logging.getLogger(__name__)

MAX_ITERATIONS = 6

# Substrings that suggest the model wrote fake tool output as text instead of
# producing a real tool call (common on small free-tier models).
_HALLUCINATION_MARKERS: tuple[str, ...] = (
    '"chunk_id"',
    "function_call",
    "tool_call",
    "<function",
)


@dataclass
class AgentResult:
    answer: str
    chunk_map: dict[int, RetrievedChunk]
    iterations: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    projected_cost_usd: float
    trace: list[dict[str, Any]]


def _looks_like_hallucinated_tool_output(content: str) -> bool:
    """Heuristic: the model emitted JSON-ish tool output as plain text."""
    return any(marker in content for marker in _HALLUCINATION_MARKERS)


@observe("run_agent")
async def run_agent(
    session: AsyncSession,
    question: str,
    query_id: uuid.UUID,
    on_status: Callable[[str], Awaitable[None]] | None = None,
) -> AgentResult:
    """Run the tool-calling loop for one question and return the cited answer."""
    llm = get_llm("synthesis")
    tools = build_tool_specs()
    state = AgentState()
    messages: list[Message] = [
        Message(role="system", content=SYSTEM_PROMPT),
        Message(role="user", content=question),
    ]
    trace: list[dict[str, Any]] = []
    input_tokens = 0
    output_tokens = 0
    cost_usd = 0.0
    projected_cost_usd = 0.0
    answer: str | None = None
    iterations = 0

    logger.info("agent run started query_id=%s", query_id)

    for iteration in range(1, MAX_ITERATIONS + 1):
        iterations = iteration
        resp = await maybe_cached_complete(llm, messages, tools=tools)
        input_tokens += resp.usage.input_tokens
        output_tokens += resp.usage.output_tokens
        cost_usd += llm.cost(resp.usage)
        projected_cost_usd += llm.projected_cost(resp.usage)

        if resp.has_tool_calls:
            messages.append(
                Message(role="assistant", content=resp.content or "", tool_calls=resp.tool_calls)
            )
            tool_names = [tc.name for tc in resp.tool_calls]
            if on_status is not None:
                await on_status(f"iteration {iteration}: {', '.join(tool_names)}")
            for tc in resp.tool_calls:
                result = await execute_tool(tc.name, tc.arguments, session, state)
                messages.append(
                    Message(role="tool", content=result, tool_call_id=tc.id, name=tc.name)
                )
            trace.append(
                {
                    "iteration": iteration,
                    "tool_calls": [
                        {"name": tc.name, "arguments": tc.arguments} for tc in resp.tool_calls
                    ],
                    "content_preview": (resp.content or "")[:200],
                }
            )
            continue

        # No tool calls: this content is the final answer.
        content = resp.content or ""
        entry: dict[str, Any] = {
            "iteration": iteration,
            "tool_calls": [],
            "content_preview": content[:200],
        }
        if iteration == 1 and _looks_like_hallucinated_tool_output(content):
            logger.warning(
                "possible hallucinated tool output on iteration 1 query_id=%s", query_id
            )
            entry["hallucination_suspected"] = True
        trace.append(entry)
        answer = content
        break

    if answer is None:
        # Iterations exhausted without a final answer; force one without tools.
        messages.append(Message(role="user", content=FINAL_ANSWER_REMINDER))
        if on_status is not None:
            await on_status("finalizing answer")
        resp = await maybe_cached_complete(llm, messages)
        input_tokens += resp.usage.input_tokens
        output_tokens += resp.usage.output_tokens
        cost_usd += llm.cost(resp.usage)
        projected_cost_usd += llm.projected_cost(resp.usage)
        answer = resp.content or ""
        iterations += 1
        trace.append(
            {
                "iteration": iterations,
                "tool_calls": [],
                "content_preview": answer[:200],
                "final_forced": True,
            }
        )

    logger.info(
        "agent run finished query_id=%s iterations=%d chunks=%d",
        query_id,
        iterations,
        len(state.chunk_map),
    )
    return AgentResult(
        answer=answer,
        chunk_map=state.chunk_map,
        iterations=iterations,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_usd=cost_usd,
        projected_cost_usd=projected_cost_usd,
        trace=trace,
    )
