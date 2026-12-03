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


@lru_cache
def get_settings() -> Settings:
    return Settings()
