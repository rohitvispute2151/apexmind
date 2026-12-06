from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, PostgresDsn, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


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
    llm_max_retries: int = 3
    llm_retry_base_seconds: float = 0.5
    llm_retry_max_seconds: float = 8.0
    llm_temperature: float = 0.0
    llm_max_tokens: int = 4600

    visual_report_enabled: bool = Field(
        default=True,
        validation_alias=AliasChoices(
            "APP_VISUAL_REPORT_ENABLED", "VISUAL_REPORT_ENABLED"
        ),
    )
    visual_report_model: str | None = Field(
        default=None,
        validation_alias=AliasChoices("APP_VISUAL_REPORT_MODEL", "VISUAL_REPORT_MODEL"),
    )
    visual_report_timeout_seconds: float = Field(
        default=45.0,
        validation_alias=AliasChoices(
            "APP_VISUAL_REPORT_TIMEOUT_SECONDS", "VISUAL_REPORT_TIMEOUT_SECONDS"
        ),
    )
    visual_report_max_tokens: int = Field(
        default=4600,
        validation_alias=AliasChoices(
            "APP_VISUAL_REPORT_MAX_TOKENS", "VISUAL_REPORT_MAX_TOKENS"
        ),
    )
    visual_report_temperature: float = 0.1

    openf1_timeout_seconds: float = 15.0
    openf1_max_retries: int = 3
    openf1_retry_backoff_seconds: float = 0.5
    openf1_retry_max_seconds: float = 10.0
    openf1_min_request_interval_seconds: float = 0.35

    mcp_connect_timeout_seconds: float = 10.0
    mcp_call_timeout_seconds: float = 20.0
    tool_default_limit: int = 200
    tool_max_limit: int = 500
    tool_max_response_bytes: int = 512_000

    max_graph_iterations: int = 12
    max_research_passes: int = 2

    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    celery_default_queue: str = "apexmind.research"
    worker_task_soft_time_limit_seconds: int = 300
    worker_task_hard_time_limit_seconds: int = 360
    worker_stale_job_timeout_seconds: int = 600
    worker_max_recovery_attempts: int = 3

    # Auth, JWT sessions, cookies & rate limiting
    jwt_secret_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("APP_JWT_SECRET_KEY", "JWT_SECRET_KEY"),
    )
    jwt_algorithm: str = Field(
        default="HS256",
        validation_alias=AliasChoices("APP_JWT_ALGORITHM", "JWT_ALGORITHM"),
    )
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 14
    auth_cookie_secure: bool = False
    auth_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    auth_access_cookie_name: str = "apexmind_access"
    auth_refresh_cookie_name: str = "apexmind_refresh"
    auth_csrf_cookie_name: str = "apexmind_csrf"
    auth_csrf_header_name: str = "X-CSRF-Token"
    auth_rate_limit_window_seconds: int = 300
    auth_login_rate_limit_per_ip: int = 20
    auth_login_rate_limit_per_account: int = 10
    auth_signup_rate_limit_per_ip: int = 10
    auth_lockout_threshold: int = 5
    auth_lockout_base_seconds: int = 30
    auth_lockout_max_seconds: int = 900
    cors_allow_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    @property
    def effective_jwt_secret(self) -> str:
        secret = self.jwt_secret_key or self.secret_key
        return secret.get_secret_value()


@lru_cache
def get_settings() -> Settings:
    return Settings()
