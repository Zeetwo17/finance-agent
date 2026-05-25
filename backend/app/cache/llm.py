"""Eval-mode LLM response cache.

``maybe_cached_complete`` is a drop-in replacement for ``llm.complete``. When
``eval_mode`` is off it is a plain passthrough. When on, responses are cached
in Redis for 1 hour under ``llm:{model}:{sha256(request)}`` so repeated eval
runs are deterministic and free. Everything is cached in eval mode, including
responses with tool calls. Redis failures degrade to passthrough.
"""

from __future__ import annotations

import hashlib
import json
import logging
from typing import Any, cast

import msgpack

from app.cache.redis_client import get_redis
from app.config import get_settings
from app.llm.base import LLMClient, LLMResponse, Message, ToolCall, Usage

log = logging.getLogger(__name__)

_TTL_SECONDS = 3600  # 1 hour


def _request_key(
    model: str,
    messages: list[Message],
    tools: list[dict[str, Any]] | None,
    temperature: float,
    max_tokens: int | None,
    response_format: dict[str, Any] | None,
) -> str:
    payload = {
        "messages": [
            {
                "role": m.role,
                "content": m.content,
                "tool_call_id": m.tool_call_id,
                "name": m.name,
                "tool_calls": [
                    {"id": tc.id, "name": tc.name, "arguments": tc.arguments}
                    for tc in (m.tool_calls or [])
                ],
            }
            for m in messages
        ],
        "tools": tools,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "response_format": response_format,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return f"llm:{model}:{digest}"


def _pack_response(response: LLMResponse) -> bytes:
    data = {
        "content": response.content,
        "tool_calls": [
            {"id": tc.id, "name": tc.name, "arguments": tc.arguments}
            for tc in response.tool_calls
        ],
        "usage": {
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
        },
        "finish_reason": response.finish_reason,
        "model": response.model,
    }
    return cast(bytes, msgpack.packb(data, default=str))


def _unpack_response(raw: bytes) -> LLMResponse:
    data = msgpack.unpackb(raw)
    return LLMResponse(
        content=data["content"],
        tool_calls=[
            ToolCall(id=tc["id"], name=tc["name"], arguments=tc["arguments"])
            for tc in data["tool_calls"]
        ],
        usage=Usage(
            input_tokens=data["usage"]["input_tokens"],
            output_tokens=data["usage"]["output_tokens"],
        ),
        finish_reason=data["finish_reason"],
        model=data["model"],
    )


async def maybe_cached_complete(
    llm: LLMClient,
    messages: list[Message],
    tools: list[dict[str, Any]] | None = None,
    temperature: float = 0.2,
    max_tokens: int | None = None,
    response_format: dict[str, Any] | None = None,
) -> LLMResponse:
    """Call ``llm.complete``, transparently cached in Redis when in eval mode."""
    if not get_settings().eval_mode:
        return await llm.complete(
            messages,
            tools=tools,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format=response_format,
        )

    key = _request_key(llm.model, messages, tools, temperature, max_tokens, response_format)
    try:
        raw: bytes | None = await get_redis().get(key)
        if raw is not None:
            log.debug("llm_cache_hit key=%s", key)
            return _unpack_response(raw)
    except Exception as exc:
        log.debug("llm_cache_get_failed key=%s err=%s", key, exc)

    response = await llm.complete(
        messages,
        tools=tools,
        temperature=temperature,
        max_tokens=max_tokens,
        response_format=response_format,
    )
    try:
        await get_redis().set(key, _pack_response(response), ex=_TTL_SECONDS)
    except Exception as exc:
        log.debug("llm_cache_set_failed key=%s err=%s", key, exc)
    return response
