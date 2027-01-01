"""Environment-based application configuration."""

from functools import lru_cache
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "ModelAtlas"
    app_version: str = "7.0.0"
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
    # V5 benchmark execution. Credentials are process environment variables only.
    benchmarks_enabled: bool = True
    openai_compatible_base_url: Optional[str] = None
    openai_api_key: Optional[str] = None
    gemini_input_price_per_million: Optional[float] = Field(default=None, ge=0)
    gemini_output_price_per_million: Optional[float] = Field(default=None, ge=0)
    openai_input_price_per_million: Optional[float] = Field(default=None, ge=0)
    openai_output_price_per_million: Optional[float] = Field(default=None, ge=0)
    benchmark_max_spend_usd: float = Field(default=25.0, gt=0)
    benchmark_max_requests_per_run: int = Field(default=1000, ge=1, le=100000)
    benchmark_max_tokens_per_run: int = Field(default=1_000_000, ge=1000)
    benchmark_max_cases: int = Field(default=100, ge=1, le=1000)
    benchmark_max_repetitions: int = Field(default=10, ge=1, le=100)
    benchmark_worker_concurrency: int = Field(default=2, ge=1, le=32)
    benchmark_max_job_attempts: int = Field(default=2, ge=1, le=5)
    benchmark_request_timeout_seconds: float = Field(default=60.0, ge=1, le=300)
    discovery_embeddings: str = Field(default="offline", pattern="^(offline|ollama)$")
    discovery_stale_days: int = Field(default=90, ge=1, le=3650)
    discovery_index_minutes: int = Field(default=60, ge=1)
    # Source name -> interval in minutes. Empty disables all internet collection.
    discovery_refresh: dict[str, int] = Field(default_factory=dict)
    discovery_smtp_host: Optional[str] = None
    discovery_smtp_user: Optional[str] = None
    discovery_smtp_password: Optional[str] = Field(default=None, repr=False)
    discovery_email_recipients: list[str] = Field(default_factory=list)

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
