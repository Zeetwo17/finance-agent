"""Jina AI embeddings via REST API (jina-embeddings-v3, 768-dim)."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.llm.base import EmbeddingClient

log = logging.getLogger(__name__)

_JINA_EMBED_URL = "https://api.jina.ai/v1/embeddings"


class JinaEmbedder(EmbeddingClient):
    dimension: int = 768

    def __init__(self, api_key: str, model: str = "jina-embeddings-v3") -> None:
        if not api_key:
            raise ValueError("JINA_API_KEY is empty. Set it in .env.")
        self._api_key = api_key
        self.model = model
        self._client = httpx.AsyncClient(timeout=120.0)

    async def _request(self, texts: list[str], task: str) -> list[list[float]]:
        resp = await self._client.post(
            _JINA_EMBED_URL,
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "input": texts,
                "task": task,
                "dimensions": self.dimension,
            },
        )
        resp.raise_for_status()
        data: dict[str, Any] = resp.json()
        # Sort by index to ensure order matches input
        sorted_embeddings = sorted(data["data"], key=lambda x: x["index"])
        return [item["embedding"] for item in sorted_embeddings]

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return await self._request(texts, task="retrieval.passage")

    async def embed_query(self, text: str) -> list[float]:
        result = await self._request([text], task="retrieval.query")
        return result[0]
