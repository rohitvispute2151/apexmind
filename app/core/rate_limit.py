"""Per-IP and per-account rate limiting + exponential temporary lockout for auth endpoints."""

import asyncio
from collections import deque
import time

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class RateLimitExceededError(Exception):
    """Raised when rate limit or temporary lockout blocks an auth attempt."""

    def __init__(self, retry_after_seconds: int, detail: str | None = None) -> None:
        self.retry_after_seconds = max(1, int(retry_after_seconds))
        super().__init__(
            detail
            or f"Too many authentication attempts. Try again in {self.retry_after_seconds} seconds."
        )


class AuthRateLimiter:
    """Sliding-window rate limiter & failure lockout using Redis with in-memory fallback."""

    def __init__(self, *, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._lock = asyncio.Lock()
        self._windows: dict[str, deque[float]] = {}
        self._failures: dict[str, tuple[int, float]] = {}  # key -> (count, locked_until_ts)
        self._redis: Redis | None = None
        self._redis_disabled = False

    async def _get_redis(self) -> Redis | None:
        if self._redis_disabled or not self._settings.celery_broker_url.startswith("redis"):
            return None
        if self._redis is None:
            try:
                self._redis = Redis.from_url(
                    self._settings.celery_broker_url,
                    socket_connect_timeout=0.5,
                    socket_timeout=0.5,
                    decode_responses=True,
                )
            except Exception:
                self._redis_disabled = True
                return None
        return self._redis

    async def check_rate_limit(
        self,
        *,
        bucket: str,
        limit: int,
        window_seconds: int,
    ) -> None:
        now = time.time()
        redis_client = await self._get_redis()
        if redis_client is not None:
            key = f"apexmind:rl:{bucket}"
            try:
                count = await redis_client.incr(key)
                if count == 1:
                    await redis_client.expire(key, window_seconds)
                if count > limit:
                    ttl = await redis_client.ttl(key)
                    raise RateLimitExceededError(
                        ttl if ttl and ttl > 0 else window_seconds
                    )
                return
            except RateLimitExceededError:
                raise
            except RedisError:
                logger.warning("Redis rate limiter unavailable; falling back to local memory")

        async with self._lock:
            q = self._windows.setdefault(bucket, deque())
            cutoff = now - window_seconds
            while q and q[0] <= cutoff:
                q.popleft()
            if len(q) >= limit:
                retry_after = int(max(1, window_seconds - (now - q[0])))
                raise RateLimitExceededError(retry_after)
            q.append(now)

    async def check_account_lockout(self, *, account_key: str) -> None:
        now = time.time()
        redis_client = await self._get_redis()
        if redis_client is not None:
            try:
                locked_until_raw = await redis_client.get(
                    f"apexmind:lockout:{account_key}"
                )
                if locked_until_raw:
                    remaining = int(float(locked_until_raw) - now)
                    if remaining > 0:
                        raise RateLimitExceededError(
                            remaining,
                            "Account temporarily locked due to repeated failed attempts.",
                        )
                return
            except RateLimitExceededError:
                raise
            except RedisError:
                pass

        async with self._lock:
            entry = self._failures.get(account_key)
            if entry is not None:
                _, locked_until = entry
                if locked_until > now:
                    raise RateLimitExceededError(
                        int(locked_until - now),
                        "Account temporarily locked due to repeated failed attempts.",
                    )

    async def record_login_failure(self, *, account_key: str) -> None:
        cfg = self._settings
        now = time.time()
        redis_client = await self._get_redis()
        if redis_client is not None:
            fail_key = f"apexmind:fail:{account_key}"
            lock_key = f"apexmind:lockout:{account_key}"
            try:
                failures = int(await redis_client.incr(fail_key))
                await redis_client.expire(fail_key, cfg.auth_lockout_max_seconds * 2)
                if failures >= cfg.auth_lockout_threshold:
                    exponent = failures - cfg.auth_lockout_threshold
                    duration = min(
                        cfg.auth_lockout_max_seconds,
                        cfg.auth_lockout_base_seconds * (2**exponent),
                    )
                    await redis_client.set(
                        lock_key,
                        str(now + duration),
                        ex=int(duration),
                    )
                return
            except RedisError:
                pass

        async with self._lock:
            prev_count, _ = self._failures.get(account_key, (0, 0.0))
            failures = prev_count + 1
            locked_until = 0.0
            if failures >= cfg.auth_lockout_threshold:
                exponent = failures - cfg.auth_lockout_threshold
                duration = min(
                    cfg.auth_lockout_max_seconds,
                    cfg.auth_lockout_base_seconds * (2**exponent),
                )
                locked_until = now + duration
            self._failures[account_key] = (failures, locked_until)

    async def clear_login_failures(self, *, account_key: str) -> None:
        redis_client = await self._get_redis()
        if redis_client is not None:
            try:
                await redis_client.delete(
                    f"apexmind:fail:{account_key}",
                    f"apexmind:lockout:{account_key}",
                )
            except RedisError:
                pass
        async with self._lock:
            self._failures.pop(account_key, None)


_default_rate_limiter: AuthRateLimiter | None = None


def get_auth_rate_limiter() -> AuthRateLimiter:
    global _default_rate_limiter
    if _default_rate_limiter is None:
        _default_rate_limiter = AuthRateLimiter()
    return _default_rate_limiter
