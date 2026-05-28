"""LangFuse tracing wrapper.

Exposes ``observe(name)`` — a decorator factory that traces sync and async
functions via LangFuse when ``LANGFUSE_PUBLIC_KEY``/``LANGFUSE_SECRET_KEY``
are configured, and degrades to a transparent no-op otherwise (keys unset,
``langfuse`` not installed, or initialization failure).
"""

from __future__ import annotations

import functools
import inspect
import logging
import os
from collections.abc import Callable
from typing import Any, TypeVar, cast

from app.config import get_settings

log = logging.getLogger(__name__)

F = TypeVar("F", bound=Callable[..., Any])

_initialized = False
_client: Any | None = None
_lf_observe: Callable[..., Any] | None = None


def _get_lf_observe() -> Callable[..., Any] | None:
    """Lazily initialize the module-level LangFuse client.

    Returns the langfuse ``observe`` decorator factory, or ``None`` when keys
    are unset or the import/initialization fails (silent no-op mode).
    """
    global _initialized, _client, _lf_observe
    if _initialized:
        return _lf_observe
    _initialized = True

    settings = get_settings()
    if not (settings.langfuse_public_key and settings.langfuse_secret_key):
        log.debug("LangFuse keys unset; tracing is a no-op.")
        return None

    # langfuse's decorator context builds its own client from LANGFUSE_* env
    # vars. pydantic-settings may have read them from .env without exporting
    # to the process environment, so make them visible before importing.
    os.environ.setdefault("LANGFUSE_PUBLIC_KEY", settings.langfuse_public_key)
    os.environ.setdefault("LANGFUSE_SECRET_KEY", settings.langfuse_secret_key)
    os.environ.setdefault("LANGFUSE_HOST", settings.langfuse_host)

    try:
        from langfuse import Langfuse
        from langfuse.decorators import observe as lf_observe

        _client = Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            host=settings.langfuse_host,
        )
        _lf_observe = lf_observe
        log.info("LangFuse tracing enabled (host=%s)", settings.langfuse_host)
    except Exception:
        log.warning("LangFuse unavailable; tracing is a no-op.", exc_info=True)
        _client = None
        _lf_observe = None
    return _lf_observe


def observe(name: str | None = None) -> Callable[[F], F]:
    """Decorator factory tracing a sync or async function via LangFuse.

    Transparent pass-through (signature preserved via ``functools.wraps``)
    when LangFuse is not configured or unavailable.
    """

    def decorator(func: F) -> F:
        lf_observe = _get_lf_observe()
        if lf_observe is not None:
            try:
                return cast(F, lf_observe(name=name or func.__name__)(func))
            except Exception:
                log.warning(
                    "LangFuse observe failed for %s; using no-op wrapper.",
                    func.__name__,
                    exc_info=True,
                )

        if inspect.iscoroutinefunction(func):

            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                return await func(*args, **kwargs)

            return cast(F, async_wrapper)

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            return func(*args, **kwargs)

        return cast(F, sync_wrapper)

    return decorator


def trace_url(trace_id: str) -> str:
    """Public URL of a LangFuse trace, for logs and error reports."""
    settings = get_settings()
    return f"{settings.langfuse_host}/trace/{trace_id}"
