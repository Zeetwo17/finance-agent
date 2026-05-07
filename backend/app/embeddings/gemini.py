"""Gemini embeddings via REST API (gemini-embedding-001, 768-dim via truncation)."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.llm.base import EmbeddingClient

log = logging.getLogger(__name__)

_GEMINI_EMBED_URL = "https://generativelanguage.googleapis.com/v1/models/{model}:embedContent"
_GEMINI_BATCH_URL = "https://generativelanguage.googleapis.com/v1/models/{model}:batchEmbedContents"


class GeminiEmbedder(EmbeddingClient):
    dimension: int = 768

    def __init__(self, api_key: str, model: str = "gemini-embedding-001") -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is empty. Set it in .env.")
        self._api_key = api_key
        self.model = model
        self._client = httpx.AsyncClient(timeout=60.0)

    async def _request(self, url: str, body: dict[str, Any]) -> dict[str, Any]:
        resp = await self._client.post(
            url,
            params={"key": self._api_key},
            json=body,
        )
        resp.raise_for_status()
        return resp.json()  # type: ignore[no-any-return]

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        url = _GEMINI_BATCH_URL.format(model=self.model)
        requests = [
            {
                "model": f"models/{self.model}",
                "content": {"parts": [{"text": t}]},
                "taskType": "RETRIEVAL_DOCUMENT",
                "outputDimensionality": self.dimension,
            }
            for t in texts
        ]
        data = await self._request(url, {"requests": requests})
        return [e["values"] for e in data["embeddings"]]

    async def embed_query(self, text: str) -> list[float]:
        url = _GEMINI_EMBED_URL.format(model=self.model)
        body = {
            "model": f"models/{self.model}",
            "content": {"parts": [{"text": text}]},
            "taskType": "RETRIEVAL_QUERY",
            "outputDimensionality": self.dimension,
        }
        data = await self._request(url, body)
        return data["embedding"]["values"]  # type: ignore[no-any-return]
