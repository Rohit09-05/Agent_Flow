"""
Application configuration loaded from environment variables via pydantic-settings.
All secrets come from .env — never hardcoded.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # ── LLM provider ──────────────────────────────────────────────────────────
    provider: str = "openai"
    llm_base_url: str = "https://api.openai.com/v1"
    api_key: str = Field(default="", alias="API_KEY")
    model: str = "gpt-4o-mini"
    validator_model: str = "gpt-4o-mini"

    # Gemini provider (executor, researcher, writer)
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_base_url: str = Field(default="https://generativelanguage.googleapis.com/v1beta/openai", alias="GEMINI_BASE_URL")
    gemini_model: str = Field(default="gemini-3.8-flash", alias="GEMINI_MODEL")

    # Secondary / fallback provider
    fallback_base_url: str = ""
    fallback_api_key: str = ""
    fallback_model: str = ""

    # ── Execution limits ───────────────────────────────────────────────────────
    max_retries_per_step: int = 2
    max_tool_calls_per_step: int = 5
    max_llm_calls_per_run: int = 50
    max_run_time_seconds: int = 600

    # ── Database ───────────────────────────────────────────────────────────────
    database_url: str = "sqlite+aiosqlite:///./agentflow.db"

    # ── CORS ───────────────────────────────────────────────────────────────────
    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:3000"]

    # ── Tools ──────────────────────────────────────────────────────────────────
    # web_search backend: "tavily" or "duckduckgo"
    search_backend: Literal["tavily", "duckduckgo"] = "duckduckgo"
    tavily_api_key: str = ""

    # ── Feature flags ─────────────────────────────────────────────────────────
    enable_response_cache: bool = True

    # ── Logging ───────────────────────────────────────────────────────────────
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance (loaded once at startup)."""
    return Settings()
