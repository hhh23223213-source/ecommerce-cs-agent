"""Application settings loaded from environment / backend/.env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = BASE_DIR / "data" / "chengzhou.db"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "澄舟售后 API"
    app_version: str = "1.0.0"
    debug: bool = False

    # Database
    database_url: str = ""

    # LLM (Alibaba Cloud Bailian / OpenAI-compatible)
    llm_api_key: str = ""
    llm_base_url: str = "https://maas.qianwenaiapi.com/compatible-mode/v1"
    llm_model: str = "qwen4-max"
    llm_embedding_model: str = "text-embedding-v4"
    llm_enabled: bool = True
    llm_timeout_seconds: float = 25.0
    llm_max_retries: int = 1
    llm_temperature: float = 0.3
    llm_max_tokens_reply: int = 420

    # Auth
    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720
    demo_auth_enabled: bool = True
    demo_password: str = "demo1234"

    # CORS
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173,http://127.0.0.1:4173"

    # RAG
    retrieval_top_k: int = 2
    retrieval_min_relevance: float = 0.74
    vector_min_similarity: float = 0.62

    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        DEFAULT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{DEFAULT_DB_PATH.as_posix()}"

    @property
    def llm_ready(self) -> bool:
        return bool(self.llm_enabled and self.llm_api_key.strip())

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
