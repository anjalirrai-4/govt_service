"""Offline unit tests for GroqLLMClient and Gemini->Groq FallbackLLMClient."""

from __future__ import annotations

import json
from typing import Any

from app.config import Settings
from app.llm import (
    FallbackLLMClient,
    GeminiLLMClient,
    GroqLLMClient,
    get_llm_client,
)
from app.understanding import Understanding


class _FakeHttpResp:
    def __init__(self, status_code: int, payload: dict[str, Any]) -> None:
        self.status_code = status_code
        self._payload = payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self) -> dict[str, Any]:
        return self._payload


class _FailingPrimary:
    def llm_json(self, prompt: str, schema: type[Any], system: str) -> Any:
        raise RuntimeError("Gemini quota exceeded")

    def llm_text(self, prompt: str, system: str) -> str:
        raise RuntimeError("Gemini quota exceeded")


class _HealthyFallback:
    def llm_json(self, prompt: str, schema: type[Any], system: str) -> Any:
        return Understanding(
            standalone_query="birth certificate documents",
            language="en",
            service="birth_certificate",
            confidence=0.92,
        )

    def llm_text(self, prompt: str, system: str) -> str:
        return "Translated via fallback"


def test_groq_client_json_and_text_enforce_temperature_zero() -> None:
    calls: list[dict[str, Any]] = []

    def fake_post(url: str, headers: dict[str, str], json: dict[str, Any], timeout: int) -> Any:
        calls.append({"url": url, "headers": headers, "body": json, "timeout": timeout})
        if "response_format" in json:
            return _FakeHttpResp(
                200,
                {
                    "choices": [
                        {
                            "message": {
                                "content": (
                                    '{"standalone_query": "fee for trade licence", '
                                    '"language": "en", "service": "trade_licence", '
                                    '"confidence": 0.91}'
                                )
                            }
                        }
                    ]
                },
            )
        return _FakeHttpResp(200, {"choices": [{"message": {"content": "Summary text"}}]})

    client = GroqLLMClient(
        api_key="test-groq-key",
        model="llama-3.3-70b-versatile",
        http_post=fake_post,
    )
    u = client.llm_json('{"msg": "fee"}', Understanding, "sys")
    assert u.service == "trade_licence"
    assert calls[0]["body"]["temperature"] == 0
    assert calls[0]["body"]["response_format"] == {"type": "json_object"}
    assert "Bearer test-groq-key" in calls[0]["headers"]["Authorization"]

    txt = client.llm_text("hello", "sys")
    assert txt == "Summary text"
    assert calls[1]["body"]["temperature"] == 0
    assert json.loads(json.dumps(calls[1]["body"]))["model"] == "llama-3.3-70b-versatile"


def test_fallback_llm_client_switches_on_primary_failure() -> None:
    fb = FallbackLLMClient(primary=_FailingPrimary(), fallback=_HealthyFallback())
    u = fb.llm_json("{}", Understanding, "sys")
    assert u.service == "birth_certificate"
    assert fb.llm_text("hi", "sys") == "Translated via fallback"


def test_get_llm_client_wires_gemini_with_groq_fallback() -> None:
    settings = Settings(
        LLM_PROVIDER="gemini",
        GEMINI_API_KEY="gem-dummy",
        GROQ_API_KEY="groq-dummy",
    )
    client = get_llm_client(settings)
    assert isinstance(client, FallbackLLMClient)
    assert isinstance(client.primary, GeminiLLMClient)
    assert isinstance(client.fallback, GroqLLMClient)
