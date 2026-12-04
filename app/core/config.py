from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import AliasChoices, Field, PostgresDsn, SecretStr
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

    llm_provider: str = "gemini"
    llm_model: str = "gemini-3.5-flash-lite"
    llm_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("APP_GEMINI_API_KEY", "GEMINI_API_KEY"),
    )
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    llm_fallback_provider: str | None = "groq"
    llm_fallback_model: str = "llama-3.3-70b-versatile"
    groq_api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("APP_GROQ_API_KEY", "GROQ_API_KEY"),
    )
    groq_base_url: str = "https://api.groq.com/openai/v1"
    llm_timeout_seconds: float = 30.0
    llm_temperature: float = 0.0
    llm_max_tokens: int = 1200

    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    celery_default_queue: str = "apexmind.research"


@lru_cache
def get_settings() -> Settings:
    return Settings()
