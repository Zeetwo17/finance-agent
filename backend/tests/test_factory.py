"""Tests for the LLM/embedder factory wiring."""

from __future__ import annotations

import pytest

from app.config import get_settings
from app.embeddings.gemini import GeminiEmbedder
from app.llm.factory import get_embedder, get_llm
from app.llm.openrouter import OpenRouterClient


def test_synthesis_role_returns_openrouter_with_synthesis_model() -> None:
    llm = get_llm("synthesis")
    assert isinstance(llm, OpenRouterClient)
    assert llm.model == get_settings().openrouter_synthesis_model


def test_cheap_role_uses_verify_model() -> None:
    llm = get_llm("cheap")
    assert isinstance(llm, OpenRouterClient)
    assert llm.model == get_settings().openrouter_verify_model


def test_verify_role_uses_verify_model() -> None:
    llm = get_llm("verify")
    assert isinstance(llm, OpenRouterClient)
    assert llm.model == get_settings().openrouter_verify_model


def test_get_llm_is_cached_per_role() -> None:
    assert get_llm("synthesis") is get_llm("synthesis")


def test_get_embedder_returns_gemini_768() -> None:
    embedder = get_embedder()
    assert isinstance(embedder, GeminiEmbedder)
    assert embedder.dimension == 768


def test_unknown_provider_raises_value_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "bogus")
    # Both factories are lru_cached on top of cached settings, so clear both
    # to force re-reading the patched environment.
    get_settings.cache_clear()
    get_llm.cache_clear()
    # Settings validation rejects the bogus provider (pydantic ValidationError
    # is a ValueError subclass); a hypothetical unvalidated value would hit
    # the factory's own ValueError branch. Either way: ValueError.
    with pytest.raises(ValueError):
        get_llm("synthesis")
