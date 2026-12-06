"""PostgreSQL LangGraph checkpointer and stable thread configuration helpers."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from app.core.config import get_settings


def normalize_postgres_conn_string(database_url: str) -> str:
    """Convert SQLAlchemy async URLs (e.g. postgresql+asyncpg://) to libpq/psycopg format."""
    for driver_suffix in ("+asyncpg", "+psycopg", "+psycopg2"):
        if f"postgresql{driver_suffix}://" in database_url:
            return database_url.replace(
                f"postgresql{driver_suffix}://", "postgresql://", 1
            )
    return database_url


def get_thread_config(
    thread_id: str, *, recursion_limit: int | None = None
) -> dict[str, Any]:
    """Build a LangGraph runnable config bound to a stable conversation thread ID."""
    config: dict[str, Any] = {"configurable": {"thread_id": thread_id}}
    if recursion_limit is not None:
        config["recursion_limit"] = recursion_limit
    return config


def get_job_checkpoint_thread_id(
    thread_id: str, job_id: object, *, user_id: object | None = None
) -> str:
    """Build a user- and job-scoped LangGraph checkpointer key."""
    if user_id is not None:
        return f"u:{user_id}:{thread_id}:job:{job_id}"
    return f"{thread_id}:job:{job_id}"


@asynccontextmanager
async def postgres_checkpointer(
    conn_string: str | None = None,
) -> AsyncIterator[AsyncPostgresSaver]:
    """Yield an initialized AsyncPostgresSaver backed by PostgreSQL."""
    raw_url = conn_string or str(get_settings().database_url)
    pg_url = normalize_postgres_conn_string(raw_url)
    async with AsyncPostgresSaver.from_conn_string(pg_url) as saver:
        await saver.setup()
        yield saver
