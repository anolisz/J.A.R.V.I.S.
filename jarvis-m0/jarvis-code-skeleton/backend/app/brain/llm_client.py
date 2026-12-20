from typing import Any

import httpx


class OllamaClient:
    def __init__(self, base_url: str, model: str):
        self.base_url, self.model = base_url.rstrip("/"), model
        self.client = httpx.AsyncClient(timeout=httpx.Timeout(120, connect=3))

    async def health_status(self) -> str:
        try:
            response = await self.client.get(f"{self.base_url}/api/tags")
            response.raise_for_status()
            return "available"
        except httpx.HTTPError:
            return "unavailable"

    async def chat(self, messages: list[dict[str, Any]]) -> str:
        # TODO(JARVIS): implement /api/chat, streaming, tool calls and cancellation.
        raise NotImplementedError("Ollama chat adapter not implemented")

    async def close(self):
        await self.client.aclose()
