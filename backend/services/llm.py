import os
import random
from dataclasses import dataclass
from typing import List, Protocol, Optional

import httpx


@dataclass
class ChatMessage:
    role: str  # "system" | "user" | "assistant"
    content: str


@dataclass
class LLMRequest:
    messages: List[ChatMessage]
    model: Optional[str] = None
    temperature: float = 0.2
    max_tokens: int = 800


class LLMInterface(Protocol):
    async def generate(self, request: LLMRequest) -> str:  # returns raw text/JSON
        ...


class OpenAIAdapter(LLMInterface):
    """LLM provider via OpenAI API."""

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY", "")
        self.model = model or os.getenv("LLM_MODEL", "gpt-4o-mini")
        self._client = httpx.AsyncClient(timeout=30)

    async def generate(self, request: LLMRequest) -> str:
        if not self.api_key:
            return "OPENAI_API_KEY is not set"
        payload = {
            "model": request.model or self.model,
            "messages": [msg.__dict__ for msg in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        # NOTE: Using direct HTTP call keeps us provider-agnostic; swap to SDK if desired.
        resp = await self._client.post(
            "https://api.openai.com/v1/chat/completions",
            json=payload,
            headers={"Authorization": f"Bearer {self.api_key}"},
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]


class VLLMAdapter(LLMInterface):
    """LLM provider via local vLLM-compatible OpenAI server."""

    def __init__(self, base_url: Optional[str] = None, model: Optional[str] = None):
        self.base_url = base_url or os.getenv("VLLM_URL", "http://localhost:8001/v1")
        self.model = model or os.getenv("VLLM_MODEL", os.getenv("LLM_MODEL", "gpt-4o-mini"))
        self._client = httpx.AsyncClient(base_url=self.base_url, timeout=30)

    async def generate(self, request: LLMRequest) -> str:
        payload = {
            "model": request.model or self.model,
            "messages": [msg.__dict__ for msg in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        resp = await self._client.post("/chat/completions", json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]


class StubAdapter(LLMInterface):
    """Fallback for dev environments without keys; returns deterministic text."""

    async def generate(self, request: LLMRequest) -> str:
        return "LLM stub: please configure provider"


class RouterAdapter(LLMInterface):
    """A/B tester and provider router."""

    def __init__(self, primary: LLMInterface, secondary: Optional[LLMInterface] = None, secondary_share: float = 0.0):
        self.primary = primary
        self.secondary = secondary
        self.secondary_share = secondary_share  # 0..1 for A/B share

    async def generate(self, request: LLMRequest) -> str:
        if self.secondary and random.random() < self.secondary_share:
            return await self.secondary.generate(request)
        return await self.primary.generate(request)


def get_llm_client() -> LLMInterface:
    """Factory that returns an LLM client with routing support."""
    provider = os.getenv("LLM_PROVIDER", "openai")
    ab_share = float(os.getenv("LLM_AB_TEST_SHARE", "0"))

    openai_client = OpenAIAdapter()
    vllm_client = VLLMAdapter()

    if provider == "vllm":
        return vllm_client
    if provider == "openai":
        return openai_client
    if provider == "stub":
        return StubAdapter()
    # "router" mode: A/B or weighted routing
    return RouterAdapter(primary=openai_client, secondary=vllm_client, secondary_share=ab_share)
