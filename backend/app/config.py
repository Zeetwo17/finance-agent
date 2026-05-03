"""Application settings loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Strongly-typed app configuration. Validated at process startup."""

    model_config = SettingsConfigDict(
        env_file=(".env", ".env.local"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ----- Providers -----
    llm_provider: Literal["openrouter"] = "openrouter"
    embedding_provider: Literal["gemini", "jina"] = "gemini"

    # OpenRouter
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_synthesis_model: str = "meta-llama/llama-3.3-70b-instruct:free"
    openrouter_verify_model: str = "qwen/qwen-2.5-7b-instruct:free"
    openrouter_http_referer: str = "http://localhost:3000"
    openrouter_x_title: str = "Financial Research Agent"

    # Gemini embeddings
    gemini_api_key: str = ""
    gemini_embedding_model: str = "gemini-embedding-001"

    # Jina AI embeddings
    jina_api_key: str = ""
    jina_embedding_model: str = "jina-embeddings-v3"

    # ----- Database / cache -----
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/finance_agent"
    redis_url: str = "redis://localhost:6379/0"

    # ----- Observability -----
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"
    sentry_dsn: str = ""

    # ----- App -----
    app_env: Literal["local", "staging", "production"] = "local"
    log_level: str = "INFO"
    git_sha: str = "local"
    eval_mode: bool = False
    cors_origins: str = "http://localhost:3000"

    # ----- SEC EDGAR -----
    sec_user_agent: str = "Research Agent research@example.com"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
