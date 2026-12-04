import json
import unittest

import httpx

from app.planning.schemas import RawResearchPlan
from app.services.llm import LLMConfigurationError, LLMService


class TestLLMServiceGeminiAndGroqFallback(unittest.IsolatedAsyncioTestCase):
    async def test_gemini_primary_succeeds(self) -> None:
        plan_json = json.dumps(
            {
                "tasks": [
                    {
                        "task_type": "strategy_analysis",
                        "description": "Compare pit stop timing",
                        "required_data": ["laps", "pit_stops"],
                    }
                ],
                "requires_historical_data": True,
            }
        )
        seen_urls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen_urls.append(str(request.url))
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {"content": {"parts": [{"text": plan_json}]}}
                    ]
                },
            )

        llm = LLMService(
            provider="gemini",
            model="gemini-2.5-flash",
            api_key="gem-key",
            fallback_provider="groq",
            fallback_model="llama-3.3-70b-versatile",
            fallback_api_key="groq-key",
            max_retries=0,
            client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        )
        try:
            res = await llm.complete_json(
                system_prompt="sys",
                user_prompt="user",
                response_schema=RawResearchPlan,
            )
            self.assertEqual(len(res.tasks), 1)
            self.assertEqual(res.tasks[0].task_type, "strategy_analysis")
            self.assertEqual(len(seen_urls), 1)
            self.assertIn("generativelanguage.googleapis.com", seen_urls[0])
        finally:
            await llm.close()

    async def test_gemini_failure_falls_back_to_groq(self) -> None:
        plan_json = json.dumps(
            {
                "tasks": [
                    {
                        "task_type": "tyre_analysis",
                        "description": "Compare tyre stints",
                        "required_data": ["stints", "laps"],
                    }
                ],
                "requires_historical_data": True,
            }
        )
        called_hosts: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            called_hosts.append(request.url.host)
            if request.url.host == "generativelanguage.googleapis.com":
                return httpx.Response(429, text="rate limited")
            if request.url.host == "api.groq.com":
                body = json.loads(request.content.decode())
                self.assertEqual(body["response_format"], {"type": "json_object"})
                return httpx.Response(
                    200,
                    json={"choices": [{"message": {"content": plan_json}}]},
                )
            return httpx.Response(500)

        llm = LLMService(
            provider="gemini",
            model="gemini-2.5-flash",
            api_key="gem-key",
            fallback_provider="groq",
            fallback_model="llama-3.3-70b-versatile",
            fallback_api_key="groq-key",
            max_retries=0,
            client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        )
        try:
            res = await llm.complete_json(
                system_prompt="sys",
                user_prompt="user",
                response_schema=RawResearchPlan,
            )
            self.assertEqual(res.tasks[0].task_type, "tyre_analysis")
            self.assertEqual(
                called_hosts,
                ["generativelanguage.googleapis.com", "api.groq.com"],
            )
        finally:
            await llm.close()

    async def test_missing_keys_raises_configuration_error(self) -> None:
        llm = LLMService(
            provider="gemini",
            api_key="",
            fallback_provider="groq",
            fallback_api_key="",
        )
        try:
            with self.assertRaises(LLMConfigurationError):
                await llm.complete_json(
                    system_prompt="sys",
                    user_prompt="user",
                    response_schema=RawResearchPlan,
                )
        finally:
            await llm.close()


if __name__ == "__main__":
    unittest.main()
