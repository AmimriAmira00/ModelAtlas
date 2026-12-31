"""Environment-based application configuration."""

from functools import lru_cache
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "ModelAtlas"
    app_version: str = "3.0.0"
    environment: str = "local"
    debug: bool = False
    database_url: str = "postgresql+psycopg://modelatlas:modelatlas@localhost:5432/modelatlas"
    test_database_url: Optional[str] = None
    cors_origins: str = "http://localhost:8000,http://127.0.0.1:8000,http://localhost:5173,http://127.0.0.1:5173"
    secret_key: str = "change-me-in-env"
    access_token_expire_minutes: int = Field(default=60 * 24 * 7, ge=15)  # 7 days
    password_min_length: int = 10
    # V3 advisor configuration: deterministic by default; AI adapters are opt-in.
    enable_ai_analysis: bool = False
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "llama3.2"
    gemini_model: str = "gemini-2.0-flash"
    gemini_api_key: Optional[str] = None
    max_import_bytes: int = Field(default=512 * 1024, ge=1024, le=5 * 1024 * 1024)

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
