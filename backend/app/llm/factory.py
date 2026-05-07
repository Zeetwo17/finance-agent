"""LLM and embedder factory — the only place consumers should import from."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from app.config import get_settings
from app.embeddings.gemini import GeminiEmbedder
from app.embeddings.jina import JinaEmbedder
from app.llm.base import EmbeddingClient, LLMClient
from app.llm.openrouter import OpenRouterClient

Role = Literal["synthesis", "cheap", "verify"]


@lru_cache(maxsize=4)
def get_llm(role: Role = "synthesis") -> LLMClient:
    settings = get_settings()

    if settings.llm_provider == "openrouter":
        if role == "synthesis":
            model = settings.openrouter_synthesis_model
        elif role in ("cheap", "verify"):
            model = settings.openrouter_verify_model
        else:
            raise ValueError(f"Unknown role: {role!r}")
        return OpenRouterClient(
            api_key=settings.openrouter_api_key,
            model=model,
            base_url=settings.openrouter_base_url,
            http_referer=settings.openrouter_http_referer,
            x_title=settings.openrouter_x_title,
        )

    raise ValueError(f"Unknown LLM_PROVIDER: {settings.llm_provider!r}")


@lru_cache(maxsize=1)
def get_embedder() -> EmbeddingClient:
    settings = get_settings()

    if settings.embedding_provider == "gemini":
        return GeminiEmbedder(
            api_key=settings.gemini_api_key,
            model=settings.gemini_embedding_model,
        )

    if settings.embedding_provider == "jina":
        return JinaEmbedder(
            api_key=settings.jina_api_key,
            model=settings.jina_embedding_model,
        )

    raise ValueError(f"Unknown EMBEDDING_PROVIDER: {settings.embedding_provider!r}")
