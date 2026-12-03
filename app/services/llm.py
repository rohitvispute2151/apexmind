"""Configurable async LLM service supporting structured JSON responses."""

import json
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import Settings, get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class LLMError(Exception):
    """Base exception for LLM service failures."""


class LLMConfigurationError(LLMError):
    """Raised when required LLM configuration (such as API key) is missing."""


class LLMTimeoutError(LLMError):
    """Raised when an LLM API call times out."""


class LLMHTTPError(LLMError):
    """Raised when an LLM API returns an HTTP error status."""

    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        super().__init__(f"LLM HTTP {status_code}: {detail}")


class LLMResponseFormatError(LLMError):
    """Raised when the LLM returns malformed JSON or schema-invalid output."""


class LLMService:
    """Configurable LLM client supporting OpenAI-compatible and Gemini endpoints."""

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        provider: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout_seconds: float | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        cfg = settings or get_settings()
        self.provider = (provider or cfg.llm_provider).lower()
        self.model = model or cfg.llm_model
        self.api_key = (
            api_key
            if api_key is not None
            else (cfg.llm_api_key.get_secret_value() if cfg.llm_api_key else None)
        )
        self.base_url = (base_url or cfg.llm_base_url).rstrip("/")
        self.timeout_seconds = (
            timeout_seconds if timeout_seconds is not None else cfg.llm_timeout_seconds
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

    async def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_schema: type[SchemaT],
    ) -> SchemaT:
        """Send a prompt and validate the returned JSON against response_schema."""
        if not self.api_key:
            raise LLMConfigurationError(
                "LLM API key is not configured (set APP_LLM_API_KEY)"
            )

        raw_content = await self._call_provider(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            json_schema=response_schema.model_json_schema(),
        )
        cleaned = self._strip_json_fences(raw_content)
        try:
            payload = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise LLMResponseFormatError(
                f"LLM returned invalid JSON: {exc}"
            ) from exc

        try:
            return response_schema.model_validate(payload)
        except ValidationError as exc:
            raise LLMResponseFormatError(
                f"LLM output failed schema validation: {exc}"
            ) from exc

    async def _call_provider(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any],
    ) -> str:
        if self.provider in {"openai", "openai_compatible"}:
            return await self._call_openai_compatible(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                json_schema=json_schema,
            )
        if self.provider == "gemini":
            return await self._call_gemini(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
            )
        raise LLMConfigurationError(f"Unsupported LLM provider: '{self.provider}'")

    async def _call_openai_compatible(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any],
    ) -> str:
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        body: dict[str, Any] = {
            "model": self.model,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "research_plan",
                    "strict": False,
                    "schema": json_schema,
                },
            },
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        data = await self._post_json(url, headers=headers, body=body)
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMResponseFormatError(
                f"Unexpected OpenAI response structure: {data}"
            ) from exc

    async def _call_gemini(self, *, system_prompt: str, user_prompt: str) -> str:
        url = (
            f"{self.base_url}/models/{self.model}:generateContent"
            f"?key={self.api_key}"
        )
        headers = {"Content-Type": "application/json"}
        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": self.temperature,
                "maxOutputTokens": self.max_tokens,
                "responseMimeType": "application/json",
            },
        }
        data = await self._post_json(url, headers=headers, body=body)
        try:
            return data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMResponseFormatError(
                f"Unexpected Gemini response structure: {data}"
            ) from exc

    async def _post_json(
        self, url: str, *, headers: dict[str, str], body: dict[str, Any]
    ) -> dict[str, Any]:
        try:
            response = await self._client.post(url, headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("LLM API request timed out") from exc
        except httpx.HTTPError as exc:
            raise LLMError(f"LLM transport error: {exc}") from exc

        if response.status_code >= 400:
            raise LLMHTTPError(response.status_code, response.text[:300])

        return response.json()
