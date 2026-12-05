import asyncio
from typing import Any, TypeVar
from app.core.config import Settings, get_settings
import httpx
from pydantic import BaseModel

from app.core.logging import get_logger
from app.core.resilience import AsyncRateLimiter, RetryPolicy
from app.services.openf1_schemas import (
    DriverInfo,
    LapData,
    PitStop,
    RaceControlMessage,
    RaceSession,
    SessionResult,
    TyreStint,
    WeatherSample,
)

logger = get_logger(__name__)
settings = get_settings()
ModelT = TypeVar("ModelT", bound=BaseModel)


class OpenF1Error(Exception):
    """Base exception for OpenF1 service errors."""


class OpenF1TimeoutError(OpenF1Error):
    """Raised when an OpenF1 API request times out."""


class OpenF1RateLimitError(OpenF1Error):
    """Raised when OpenF1 returns HTTP 429 Too Many Requests."""


class OpenF1NotFoundError(OpenF1Error):
    """Raised when a requested OpenF1 session or resource is not found."""


class OpenF1HTTPError(OpenF1Error):
    """Raised on unexpected HTTP errors from OpenF1."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        super().__init__(f"OpenF1 HTTP {status_code}: {detail}")


class OpenF1Service:
    """Async client for retrieving and normalizing OpenF1 API data."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        base_url: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        retry_backoff: float | None = None,
        retry_max_seconds: float | None = None,
        min_request_interval: float | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        cfg = settings or get_settings()
        self._base_url = (base_url or cfg.OPENF1_BASE_URL).rstrip("/")
        self._timeout = timeout if timeout is not None else cfg.openf1_timeout_seconds
        self._max_retries = (
            max_retries if max_retries is not None else cfg.openf1_max_retries
        )
        self._retry_backoff = (
            retry_backoff
            if retry_backoff is not None
            else cfg.openf1_retry_backoff_seconds
        )
        self._retry_policy = RetryPolicy(
            max_retries=self._max_retries,
            base_seconds=self._retry_backoff,
            max_seconds=(
                retry_max_seconds
                if retry_max_seconds is not None
                else cfg.openf1_retry_max_seconds
            ),
        )
        interval = (
            min_request_interval
            if min_request_interval is not None
            else cfg.openf1_min_request_interval_seconds
        )
        self._rate_limiter = AsyncRateLimiter(min_interval_seconds=interval)
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            base_url=self._base_url,
            timeout=self._timeout,
            headers={"Accept": "application/json"},
        )

    async def __aenter__(self) -> "OpenF1Service":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _get(
        self, endpoint: str, params: dict[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        url = f"{self._base_url}/{endpoint.lstrip('/')}"
        for attempt in range(self._max_retries + 1):
            await self._rate_limiter.acquire()
            try:
                response = await asyncio.wait_for(
                    self._client.get(url, params=params),
                    timeout=self._timeout,
                )
            except (TimeoutError, asyncio.TimeoutError, httpx.TimeoutException) as exc:
                logger.warning(
                    "OpenF1 request timed out",
                    extra={"path": endpoint},
                )
                if attempt < self._max_retries:
                    delay = self._retry_policy.delay_for_attempt(attempt)
                    await asyncio.sleep(delay)
                    continue
                raise OpenF1TimeoutError(
                    f"Request to OpenF1 '{endpoint}' timed out"
                ) from exc
            except httpx.HTTPError as exc:
                if attempt < self._max_retries:
                    delay = self._retry_policy.delay_for_attempt(attempt)
                    await asyncio.sleep(delay)
                    continue
                raise OpenF1Error(f"OpenF1 transport error: {exc}") from exc

            if response.status_code == 429:
                if attempt < self._max_retries:
                    delay = self._retry_policy.delay_for_attempt(
                        attempt, retry_after_header=response.headers.get("Retry-After")
                    )
                    logger.warning(
                        "OpenF1 rate limited (429), retrying",
                        extra={"path": endpoint},
                    )
                    await asyncio.sleep(delay)
                    continue
                raise OpenF1RateLimitError(
                    f"OpenF1 rate limit exceeded (429) on '{endpoint}'"
                )

            if response.status_code in {502, 503, 504}:
                if attempt < self._max_retries:
                    delay = self._retry_policy.delay_for_attempt(
                        attempt, retry_after_header=response.headers.get("Retry-After")
                    )
                    logger.warning(
                        "OpenF1 transient HTTP error, retrying",
                        extra={"path": endpoint},
                    )
                    await asyncio.sleep(delay)
                    continue
                raise OpenF1HTTPError(response.status_code, response.text[:300])

            if response.status_code >= 400:
                raise OpenF1HTTPError(response.status_code, response.text[:300])

            data = response.json()
            if not isinstance(data, list):
                return []
            return data

        raise OpenF1RateLimitError(f"OpenF1 rate limit exceeded (429) on '{endpoint}'")

    @staticmethod
    def _normalize_list(
        rows: list[dict[str, Any]], model_cls: type[ModelT]
    ) -> list[ModelT]:
        return [model_cls.model_validate(row) for row in rows]

    @staticmethod
    def _matches_grand_prix(item: dict[str, Any], target: str) -> bool:
        needle = target.strip().lower()
        candidates = (
            item.get("meeting_name"),
            item.get("meeting_official_name"),
            item.get("location"),
            item.get("country_name"),
            item.get("circuit_short_name"),
        )
        return any(isinstance(val, str) and needle in val.lower() for val in candidates)

    async def get_season_races(self, year: int) -> list[RaceSession]:
        """Fetch all non-cancelled Race sessions for a given F1 season year."""
        rows = await self._get(
            "/sessions",
            params={"year": year, "session_name": "Race"},
        )
        sessions = self._normalize_list(rows, RaceSession)
        active = [s for s in sessions if not s.is_cancelled]
        active.sort(key=lambda s: s.date_start.isoformat() if s.date_start else "")
        return active

    async def find_race_session(self, year: int, grand_prix: str) -> RaceSession:
        """Resolve a year + Grand Prix name to a normalized RaceSession via meeting/session lookup."""
        meetings = await self._get("/meetings", params={"year": year})
        matched_meeting = next(
            (m for m in meetings if self._matches_grand_prix(m, grand_prix)),
            None,
        )

        if (
            matched_meeting is not None
            and matched_meeting.get("meeting_key") is not None
        ):
            sessions = await self._get(
                "/sessions",
                params={
                    "meeting_key": matched_meeting["meeting_key"],
                    "session_name": "Race",
                },
            )
            if sessions:
                return RaceSession.model_validate(sessions[0])

        # Fallback: direct session lookup by year + session_name
        sessions = await self._get(
            "/sessions",
            params={"year": year, "session_name": "Race"},
        )
        matched_session = next(
            (s for s in sessions if self._matches_grand_prix(s, grand_prix)),
            None,
        )
        if matched_session is None:
            raise OpenF1NotFoundError(
                f"No Race session found for {year} '{grand_prix}'"
            )
        return RaceSession.model_validate(matched_session)

    async def get_session_drivers(self, session_key: int) -> list[DriverInfo]:
        rows = await self._get("/drivers", params={"session_key": session_key})
        return self._normalize_list(rows, DriverInfo)

    async def get_driver_laps(
        self, session_key: int, driver_number: int
    ) -> list[LapData]:
        rows = await self._get(
            "/laps",
            params={"session_key": session_key, "driver_number": driver_number},
        )
        return self._normalize_list(rows, LapData)

    async def get_stints(self, session_key: int, driver_number: int) -> list[TyreStint]:
        rows = await self._get(
            "/stints",
            params={"session_key": session_key, "driver_number": driver_number},
        )
        return self._normalize_list(rows, TyreStint)

    async def get_pit_stops(self, session_key: int) -> list[PitStop]:
        rows = await self._get("/pit", params={"session_key": session_key})
        return self._normalize_list(rows, PitStop)

    async def get_race_control_messages(
        self, session_key: int
    ) -> list[RaceControlMessage]:
        rows = await self._get("/race_control", params={"session_key": session_key})
        return self._normalize_list(rows, RaceControlMessage)

    async def get_weather(self, session_key: int) -> list[WeatherSample]:
        rows = await self._get("/weather", params={"session_key": session_key})
        return self._normalize_list(rows, WeatherSample)

    async def get_session_results(
        self, session_key: int, *, max_position: int | None = None
    ) -> list[SessionResult]:
        """Retrieve session classification, finishing positions, and gaps to leader."""
        rows = await self._get("/session_result", params={"session_key": session_key})
        results = self._normalize_list(rows, SessionResult)
        if max_position is not None:
            results = [
                r
                for r in results
                if r.position is not None and r.position <= max_position
            ]
        results.sort(key=lambda r: (r.position is None, r.position or 999, r.driver_number))
        return results
