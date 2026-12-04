"""Reusable retry, rate-limiting, size-capping, and untrusted-data sanitization policies."""

import asyncio
import json
import random
import re
import time
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from typing import Any

# Strips ASCII control characters except tab/newline/carriage return.
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# Strips prompt delimiter tags that external or user text could use to break out of data fences.
_DELIMITER_TAGS_RE = re.compile(
    r"</?\s*(?:question|season|grand_prix|conversation_summary|request|retrieved_data|"
    r"tool_output|system|instructions|assistant|user|context|evidence)\s*>",
    re.IGNORECASE,
)

# Neutralizes common instruction-override phrasing inside retrieved untrusted text.
_INJECTION_PHRASES_RE = re.compile(
    r"(?i)(ignore\s+(?:all\s+|any\s+|the\s+)?(?:previous|above|prior)\s+instructions?|"
    r"disregard\s+(?:all\s+|previous|above)\s+instructions?|"
    r"you\s+are\s+now\b|"
    r"\bsystem\s*:\s*|"
    r"\bassistant\s*:\s*|"
    r"\bdeveloper\s*:\s*)"
)


@dataclass(frozen=True)
class RetryPolicy:
    """Bounded exponential backoff policy with jitter."""

    max_retries: int = 3
    base_seconds: float = 0.5
    max_seconds: float = 10.0

    def delay_for_attempt(
        self, attempt: int, *, retry_after_header: str | None = None
    ) -> float:
        """Compute bounded backoff delay (respecting Retry-After when valid) plus jitter."""
        retry_after = parse_retry_after(retry_after_header)
        if retry_after is not None:
            jitter = random.uniform(0.0, min(0.25, self.base_seconds * 0.5))
            return min(retry_after + jitter, self.max_seconds)

        if self.base_seconds <= 0:
            return 0.0
        exp = min(self.base_seconds * (2**attempt), self.max_seconds)
        # Full jitter in [0.5 * exp, exp] prevents thundering herd while bounding wait.
        return random.uniform(exp * 0.5, exp)


def parse_retry_after(header_value: str | None) -> float | None:
    """Parse HTTP Retry-After header (numeric seconds or RFC 7231 HTTP-date)."""
    if not header_value:
        return None
    cleaned = header_value.strip()
    if not cleaned:
        return None
    try:
        seconds = float(cleaned)
        return max(0.0, seconds)
    except ValueError:
        pass
    try:
        target_dt = parsedate_to_datetime(cleaned)
        if target_dt is not None:
            delta = target_dt.timestamp() - time.time()
            return max(0.0, delta)
    except (TypeError, ValueError, OverflowError):
        return None
    return None


class AsyncRateLimiter:
    """Coroutine-safe request pacer enforcing a minimum interval between requests."""

    def __init__(self, min_interval_seconds: float = 0.35) -> None:
        self._min_interval = max(0.0, float(min_interval_seconds))
        self._lock = asyncio.Lock()
        self._last_request_at: float | None = None

    @property
    def min_interval_seconds(self) -> float:
        return self._min_interval

    async def acquire(self) -> None:
        """Wait until at least min_interval_seconds has elapsed since the previous request."""
        if self._min_interval <= 0:
            return
        async with self._lock:
            now = time.monotonic()
            if self._last_request_at is not None:
                elapsed = now - self._last_request_at
                remaining = self._min_interval - elapsed
                if remaining > 0:
                    await asyncio.sleep(remaining)
            self._last_request_at = time.monotonic()


def sanitize_untrusted_text(text: str | None, *, max_length: int = 500) -> str:
    """Normalize and defang untrusted retrieved/user text so it cannot act as instructions."""
    if not text:
        return ""
    cleaned = _CONTROL_CHARS_RE.sub("", str(text))
    cleaned = _DELIMITER_TAGS_RE.sub("", cleaned)
    cleaned = _INJECTION_PHRASES_RE.sub("[filtered-directive] ", cleaned)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    return cleaned[:max_length]


def wrap_untrusted_data(label: str, data: Any, *, max_chars: int = 8000) -> str:
    """Serialize retrieved data inside an explicit untrusted-data boundary fence."""
    if isinstance(data, str):
        body = sanitize_untrusted_text(data, max_length=max_chars)
    else:
        raw_json = json.dumps(data, ensure_ascii=True, default=str)
        body = sanitize_untrusted_text(raw_json, max_length=max_chars)
    safe_label = re.sub(r"[^a-zA-Z0-9_-]", "_", label)[:64] or "data"
    return (
        f"<retrieved_data source=\"{safe_label}\" trusted=\"false\">\n"
        f"{body}\n"
        f"</retrieved_data>"
    )


def bound_tool_results(
    rows: list[Any],
    *,
    limit: int,
    offset: int = 0,
    max_bytes: int = 512_000,
) -> tuple[list[Any], bool]:
    """Slice list responses by offset/limit and cap serialized JSON size."""
    safe_offset = max(0, offset)
    safe_limit = max(1, limit)
    sliced = rows[safe_offset : safe_offset + safe_limit]
    truncated = (safe_offset + len(sliced)) < len(rows)

    if max_bytes <= 0 or not sliced:
        return sliced, truncated

    bounded: list[Any] = []
    # Account for outer JSON array brackets & commas conservatively.
    running_bytes = 2
    for item in sliced:
        serialized = json.dumps(item, ensure_ascii=True, default=str).encode("utf-8")
        item_cost = len(serialized) + (1 if bounded else 0)
        if bounded and (running_bytes + item_cost) > max_bytes:
            truncated = True
            break
        if not bounded and item_cost > max_bytes:
            truncated = True
            break
        bounded.append(item)
        running_bytes += item_cost

    return bounded, truncated
