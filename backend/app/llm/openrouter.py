"""OpenRouter LLM client built on the OpenAI-compatible AsyncOpenAI SDK."""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

from openai import AsyncOpenAI

from app.llm.base import LLMClient, LLMResponse, Message, ToolCall, Usage

log = logging.getLogger(__name__)


class OpenRouterClient(LLMClient):
    """OpenAI-compatible client targeting OpenRouter."""

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str = "https://openrouter.ai/api/v1",
        http_referer: str = "http://localhost:3000",
        x_title: str = "Financial Research Agent",
    ) -> None:
        if not api_key:
            raise ValueError("OPENROUTER_API_KEY is empty. Set it in .env.")
        self.model = model
        self._client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
            default_headers={
                "HTTP-Referer": http_referer,
                "X-Title": x_title,
            },
        )

    @staticmethod
    def _messages_to_openai(messages: list[Message]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for m in messages:
            msg: dict[str, Any] = {"role": m.role, "content": m.content}
            if m.role == "tool":
                msg["tool_call_id"] = m.tool_call_id or ""
                if m.name:
                    msg["name"] = m.name
            if m.tool_calls:
                msg["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": json.dumps(tc.arguments),
                        },
                    }
                    for tc in m.tool_calls
                ]
                # Assistant messages with tool calls must have null/empty content.
                if not m.content:
                    msg["content"] = None
            out.append(msg)
        return out

    @staticmethod
    def _parse_tool_calls(raw_tool_calls: Any) -> list[ToolCall]:
        result: list[ToolCall] = []
        if not raw_tool_calls:
            return result
        for tc in raw_tool_calls:
            try:
                args = json.loads(tc.function.arguments) if tc.function.arguments else {}
            except json.JSONDecodeError:
                log.warning("tool_call_args_invalid_json id=%s", tc.id)
                args = {"_raw": tc.function.arguments}
            result.append(ToolCall(id=tc.id, name=tc.function.name, arguments=args))
        return result

    async def complete(
        self,
        messages: list[Message],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.2,
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> LLMResponse:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": self._messages_to_openai(messages),
            "temperature": temperature,
        }
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        if response_format is not None:
            kwargs["response_format"] = response_format

        last_err: Exception | None = None
        for _attempt in range(3):
            resp = await self._client.chat.completions.create(**kwargs)
            if resp.choices:
                break
            log.warning("openrouter_empty_response model=%s attempt=%d", self.model, _attempt + 1)
            last_err = RuntimeError(f"OpenRouter returned empty choices for model {self.model}")
            import asyncio
            await asyncio.sleep(2.0 * (_attempt + 1))
        else:
            raise last_err or RuntimeError("OpenRouter returned empty choices")

        choice = resp.choices[0]
        message = choice.message
        usage = Usage(
            input_tokens=getattr(resp.usage, "prompt_tokens", 0) or 0,
            output_tokens=getattr(resp.usage, "completion_tokens", 0) or 0,
        )
        return LLMResponse(
            content=message.content or "",
            tool_calls=self._parse_tool_calls(message.tool_calls),
            usage=usage,
            finish_reason=choice.finish_reason,
            model=self.model,
        )

    async def stream(
        self,
        messages: list[Message],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": self._messages_to_openai(messages),
            "temperature": temperature,
            "stream": True,
        }
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"

        stream = await self._client.chat.completions.create(**kwargs)
        async for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            piece = getattr(delta, "content", None)
            if piece:
                yield piece
