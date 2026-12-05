"""Configurable async LLM service with Google Gemini primary and Groq fallback."""

import asyncio
import json
from dataclasses import dataclass
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.core.resilience import RetryPolicy

logger = get_logger(__name__)

SchemaT = TypeVar("SchemaT", bound=BaseModel)

DEFAULT_BASE_URLS: dict[str, str] = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta",
    "groq": "https://api.groq.com/openai/v1",
    "openai": "https://api.openai.com/v1",
}


class LLMError(Exception):
    """Base exception for LLM service failures."""


class LLMConfigurationError(LLMError):
    """Raised when required LLM configuration (such as API key) is missing."""


class LLMTimeoutError(LLMError):
    """Raised when an LLM API call times out."""


class LLMHTTPError(LLMError):
    """Raised when an LLM API returns an HTTP error status."""

    def __init__(
        self, status_code: int, detail: str, *, retry_after: str | None = None
    ) -> None:
        self.status_code = status_code
        self.retry_after = retry_after
        super().__init__(f"LLM HTTP {status_code}: {detail}")


class LLMRateLimitError(LLMHTTPError):
    """Raised when an LLM API returns HTTP 429 Too Many Requests."""


class LLMResponseFormatError(LLMError):
    """Raised when the LLM returns malformed JSON or schema-invalid output."""


@dataclass(frozen=True)
class _ProviderTarget:
    provider: str
    model: str
    api_key: str | None
    base_url: str


class LLMService:
    """Configurable LLM client supporting Google Gemini (primary) and Groq (fallback)."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        provider: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        fallback_provider: str | None = None,
        fallback_model: str | None = None,
        fallback_api_key: str | None = None,
        fallback_base_url: str | None = None,
        timeout_seconds: float | None = None,
        max_retries: int | None = None,
        retry_base_seconds: float | None = None,
        retry_max_seconds: float | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        cfg = settings or get_settings()
        self.provider = (provider or cfg.llm_provider).lower()
        self.model = model or cfg.llm_model
        primary_secret = cfg.gemini_api_key or cfg.llm_api_key
        self.api_key = (
            api_key
            if api_key is not None
            else (primary_secret.get_secret_value() if primary_secret else None)
        )
        default_primary_url = DEFAULT_BASE_URLS.get(self.provider, cfg.llm_base_url)
        self.base_url = (base_url or default_primary_url).rstrip("/")

        self.fallback_provider = (
            fallback_provider
            if fallback_provider is not None
            else (
                cfg.llm_fallback_provider.lower() if cfg.llm_fallback_provider else None
            )
        )
        self.fallback_model = fallback_model or cfg.llm_fallback_model
        self.fallback_api_key = (
            fallback_api_key
            if fallback_api_key is not None
            else (cfg.groq_api_key.get_secret_value() if cfg.groq_api_key else None)
        )
        default_fallback_url = DEFAULT_BASE_URLS.get(
            self.fallback_provider or "", cfg.groq_base_url
        )
        self.fallback_base_url = (fallback_base_url or default_fallback_url).rstrip("/")

        self.timeout_seconds = (
            timeout_seconds if timeout_seconds is not None else cfg.llm_timeout_seconds
        )
        self.retry_policy = RetryPolicy(
            max_retries=(
                max_retries if max_retries is not None else cfg.llm_max_retries
            ),
            base_seconds=(
                retry_base_seconds
                if retry_base_seconds is not None
                else cfg.llm_retry_base_seconds
            ),
            max_seconds=(
                retry_max_seconds
                if retry_max_seconds is not None
                else cfg.llm_retry_max_seconds
            ),
        )
        self.temperature = (
            temperature if temperature is not None else cfg.llm_temperature
        )
        self.max_tokens = max_tokens if max_tokens is not None else cfg.llm_max_tokens
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=self.timeout_seconds)

    async def __aenter__(self) -> "LLMService":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    @staticmethod
    def _strip_json_fences(raw_text: str) -> str:
        text = raw_text.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        return text

    def _parse_and_validate(
        self, raw_content: str, response_schema: type[SchemaT]
    ) -> SchemaT:
        cleaned = self._strip_json_fences(raw_content)
        try:
            payload = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise LLMResponseFormatError(f"LLM returned invalid JSON: {exc}") from exc

        try:
            return response_schema.model_validate(payload)
        except ValidationError as exc:
            summary_items = [
                f"{'.'.join(str(part) for part in err.get('loc', ())) or 'root'}: {err.get('msg', 'invalid')}"
                for err in exc.errors()[:5]
            ]
            raise LLMResponseFormatError(
                f"LLM output failed schema validation ({exc.error_count()} issue(s)): "
                + "; ".join(summary_items)
            ) from exc

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[SchemaT],
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        timeout_seconds: float | None = None,
    ) -> SchemaT:
        """Send a prompt to primary LLM (Gemini) with automatic fallback (Groq)."""
        primary = _ProviderTarget(
            provider=self.provider,
            model=model or self.model,
            api_key=self.api_key,
            base_url=self.base_url,
        )
        effective_temperature = (
            temperature if temperature is not None else self.temperature
        )
        effective_max_tokens = max_tokens if max_tokens is not None else self.max_tokens
        effective_timeout = (
            timeout_seconds if timeout_seconds is not None else self.timeout_seconds
        )
        fallback = (
            _ProviderTarget(
                provider=self.fallback_provider,
                model=self.fallback_model,
                api_key=self.fallback_api_key,
                base_url=self.fallback_base_url,
            )
            if self.fallback_provider and self.fallback_api_key
            else None
        )

        if not primary.api_key and fallback is None:
            raise LLMConfigurationError(
                "No LLM API key configured (set APP_GEMINI_API_KEY / APP_LLM_API_KEY or APP_GROQ_API_KEY)"
            )

        json_schema = response_schema.model_json_schema()

        if primary.api_key:
            try:
                raw_content = await self._call_target_with_retry(
                    target=primary,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    json_schema=json_schema,
                    temperature=effective_temperature,
                    max_tokens=effective_max_tokens,
                    timeout_seconds=effective_timeout,
                )
                return self._parse_and_validate(raw_content, response_schema)
            except LLMError as exc:
                if fallback is None:
                    raise
                logger.warning(
                    "Primary LLM provider failed, falling back",
                    extra={"path": f"{primary.provider}->{fallback.provider}"},
                )
                raw_content = await self._call_target_with_retry(
                    target=fallback,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    json_schema=json_schema,
                    temperature=effective_temperature,
                    max_tokens=effective_max_tokens,
                    timeout_seconds=effective_timeout,
                )
                return self._parse_and_validate(raw_content, response_schema)

        assert fallback is not None
        logger.info(
            "Primary LLM API key missing; using fallback provider",
            extra={"path": fallback.provider},
        )
        raw_content = await self._call_target_with_retry(
            target=fallback,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            json_schema=json_schema,
            temperature=effective_temperature,
            max_tokens=effective_max_tokens,
            timeout_seconds=effective_timeout,
        )
        return self._parse_and_validate(raw_content, response_schema)

    @staticmethod
    def _is_retryable_error(exc: LLMError) -> bool:
        if isinstance(exc, (LLMConfigurationError, LLMResponseFormatError)):
            return False
        if isinstance(exc, LLMRateLimitError):
            return True
        if isinstance(exc, LLMHTTPError):
            return exc.status_code in {408, 429, 500, 502, 503, 504}
        return isinstance(exc, (LLMTimeoutError, LLMError))

    async def _call_target_with_retry(
        self,
        *,
        target: _ProviderTarget,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any],
        temperature: float | None = None,
        max_tokens: int | None = None,
        timeout_seconds: float | None = None,
    ) -> str:
        """Invoke a provider target with exponential backoff + jitter on transient errors."""
        for attempt in range(self.retry_policy.max_retries + 1):
            try:
                return await self._call_target(
                    target=target,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    json_schema=json_schema,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    timeout_seconds=timeout_seconds,
                )
            except LLMError as exc:
                if (
                    not self._is_retryable_error(exc)
                    or attempt >= self.retry_policy.max_retries
                ):
                    raise
                retry_after = exc.retry_after if isinstance(exc, LLMHTTPError) else None
                delay = self.retry_policy.delay_for_attempt(
                    attempt, retry_after_header=retry_after
                )
                logger.warning(
                    "Transient LLM failure, retrying with backoff",
                    extra={"path": f"{target.provider}:attempt={attempt + 1}"},
                )
                await asyncio.sleep(delay)

        raise LLMError("LLM retry loop exited unexpectedly")

    async def _call_target(
        self,
        *,
        target: _ProviderTarget,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any],
        temperature: float | None = None,
        max_tokens: int | None = None,
        timeout_seconds: float | None = None,
    ) -> str:
        if target.provider == "gemini":
            return await self._call_gemini(
                target=target,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout_seconds=timeout_seconds,
            )
        if target.provider in {"groq", "openai", "openai_compatible"}:
            return await self._call_openai_compatible(
                target=target,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                json_schema=json_schema,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout_seconds=timeout_seconds,
            )
        raise LLMConfigurationError(f"Unsupported LLM provider: '{target.provider}'")

    async def _call_openai_compatible(
        self,
        *,
        target: _ProviderTarget,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any],
        temperature: float | None = None,
        max_tokens: int | None = None,
        timeout_seconds: float | None = None,
    ) -> str:
        url = f"{target.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {target.api_key}",
            "Content-Type": "application/json",
        }
        response_format: dict[str, Any] = (
            {"type": "json_object"}
            if target.provider == "groq"
            else {
                "type": "json_schema",
                "json_schema": {
                    "name": "research_plan",
                    "strict": False,
                    "schema": json_schema,
                },
            }
        )
        body: dict[str, Any] = {
            "model": target.model,
            "temperature": temperature if temperature is not None else self.temperature,
            "max_tokens": max_tokens if max_tokens is not None else self.max_tokens,
            "response_format": response_format,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        data = await self._post_json(
            url, headers=headers, body=body, timeout_seconds=timeout_seconds
        )
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMResponseFormatError(
                f"Unexpected {target.provider} response structure: {data}"
            ) from exc

    async def _call_gemini(
        self,
        *,
        target: _ProviderTarget,
        system_prompt: str,
        user_prompt: str,
        temperature: float | None = None,
        max_tokens: int | None = None,
        timeout_seconds: float | None = None,
    ) -> str:
        url = (
            f"{target.base_url}/models/{target.model}:generateContent"
            f"?key={target.api_key}"
        )
        headers = {"Content-Type": "application/json"}
        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": (
                    temperature if temperature is not None else self.temperature
                ),
                "maxOutputTokens": (
                    max_tokens if max_tokens is not None else self.max_tokens
                ),
                "responseMimeType": "application/json",
            },
        }
        data = await self._post_json(
            url, headers=headers, body=body, timeout_seconds=timeout_seconds
        )
        try:
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMResponseFormatError(
                f"Unexpected Gemini response structure: {data}"
            ) from exc

    async def _post_json(
        self,
        url: str,
        *,
        headers: dict[str, str],
        body: dict[str, Any],
        timeout_seconds: float | None = None,
    ) -> dict[str, Any]:
        effective_timeout = (
            timeout_seconds if timeout_seconds is not None else self.timeout_seconds
        )
        try:
            response = await asyncio.wait_for(
                self._client.post(url, headers=headers, json=body),
                timeout=effective_timeout,
            )
        except (TimeoutError, asyncio.TimeoutError, httpx.TimeoutException) as exc:
            raise LLMTimeoutError(
                f"LLM API request timed out after {effective_timeout:.1f}s"
            ) from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"LLM transport error: {exc}") from exc

        retry_after = response.headers.get("Retry-After")
        if response.status_code == 429:
            raise LLMRateLimitError(429, response.text[:300], retry_after=retry_after)
        if response.status_code >= 400:
            raise LLMHTTPError(
                response.status_code, response.text[:300], retry_after=retry_after
            )

        return response.json()
