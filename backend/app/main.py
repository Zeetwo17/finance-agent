"""FastAPI application entry point."""

from __future__ import annotations

import logging

import sentry_sdk
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sentry_sdk.integrations.fastapi import FastApiIntegration

from app.api.queries import router as queries_router
from app.config import get_settings

settings = get_settings()

logging.basicConfig(
    level=settings.log_level,
    format='{"ts":"%(asctime)s","level":"%(levelname)s","name":"%(name)s","msg":"%(message)s"}',
)
log = logging.getLogger("app")

if settings.sentry_dsn:
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.app_env,
        release=settings.git_sha,
        traces_sample_rate=0.1,
        integrations=[FastApiIntegration()],
    )


def create_app() -> FastAPI:
    app = FastAPI(
        title="Financial Research Agent",
        version="0.1.0",
        description="Agentic RAG over SEC filings with verified citations.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/healthz")
    async def healthz() -> dict[str, bool | str]:
        return {"ok": True, "env": settings.app_env, "git_sha": settings.git_sha}

    app.include_router(queries_router, prefix="/api")
    log.info("application_started provider=%s env=%s", settings.llm_provider, settings.app_env)
    return app


app = create_app()
