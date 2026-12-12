import json
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "TraceLens"
    database_url: str = "sqlite:///./tracelens.db"
    tracelens_secret_key: str = "dev-local-secret-key-change-in-production"
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    llm_timeout_seconds: float = 30.0
    llm_max_retries: int = 2
    redact_sensitive_traces: bool = False
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    worker_enabled: bool = True
    worker_concurrency: int = 4
    worker_poll_interval_seconds: float = 0.25
    worker_lease_seconds: float = 30.0
    worker_max_attempts: int = 3

    @property
    def cors_origin_list(self) -> list[str]:
        raw = self.cors_origins.strip()
        if raw.startswith("["):
            return json.loads(raw)
        return [o.strip() for o in raw.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
