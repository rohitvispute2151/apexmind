from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import PostgresDsn, SecretStr
from functools import lru_cache


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="APP_", extra="ignore"
    )

    env: str = "local"
    database_url: PostgresDsn
    db_pool_size: int = 10
    db_max_overflow: int = 10
    db_echo: bool = False
    secret_key: SecretStr
    OPENF1_BASE_URL: str = "https://api.openf1.org/v1"

    llm_provider: str = "openai"
    llm_model: str = "gpt-4o-mini"
    llm_api_key: SecretStr | None = None
    llm_base_url: str = "https://api.openai.com/v1"
    llm_timeout_seconds: float = 30.0
    llm_temperature: float = 0.0
    llm_max_tokens: int = 1200

    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    celery_default_queue: str = "apexmind.research"


@lru_cache
def get_settings() -> Settings:
    return Settings()
