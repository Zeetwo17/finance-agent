"""Pytest configuration.

Environment defaults MUST be set before any ``app.*`` module is imported,
because ``app.config.Settings`` and ``app.db.engine`` read the environment at
import time. ``setdefault`` keeps any values the developer already exported.
"""

from __future__ import annotations

import os

os.environ.setdefault("OPENROUTER_API_KEY", "test-key")
os.environ.setdefault("GEMINI_API_KEY", "test-key")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/15")

from collections.abc import Iterator

import pytest


@pytest.fixture(autouse=True)
def clear_cached_factories() -> Iterator[None]:
    """Clear lru_cached settings/factory singletons around every test.

    ``get_settings``, ``get_llm``, and ``get_embedder`` are all ``lru_cache``d,
    so a test that monkeypatches the environment would otherwise leak its
    configuration into every later test.
    """
    from app.config import get_settings
    from app.llm.factory import get_embedder, get_llm

    get_settings.cache_clear()
    get_llm.cache_clear()
    get_embedder.cache_clear()
    yield
    get_settings.cache_clear()
    get_llm.cache_clear()
    get_embedder.cache_clear()
