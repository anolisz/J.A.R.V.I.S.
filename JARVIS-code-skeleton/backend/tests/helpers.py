"""Shared fakes for the chat-path tests."""

import asyncio
from collections.abc import AsyncIterator, Callable

import httpx

from app.brain.llm_client import ChatChunk, ChatStats, OllamaClient


class RecordingEvents:
    def __init__(self):
        self.events = []
        self.first_delta = asyncio.Event()

    async def publish(self, event):
        self.events.append(event)
        if event.type.value == "assistant_delta":
            self.first_delta.set()

    def types(self) -> list[str]:
        return [e.type.value for e in self.events]

    def states(self) -> list[str]:
        return [e.payload["state"] for e in self.events if e.type.value == "state_changed"]


class FakeLLM:
    """Scripted model. Script items: text, an Exception to raise, or "HANG" to block forever."""

    def __init__(self, *script):
        self.script = list(script)
        self.calls: list[list[dict[str, str]]] = []

    async def chat_stream(self, messages) -> AsyncIterator[ChatChunk]:
        self.calls.append(messages)
        for item in self.script:
            if isinstance(item, Exception):
                raise item
            if item == "HANG":
                await asyncio.Event().wait()
            yield ChatChunk(text=item)
        yield ChatChunk(done=True, stats=ChatStats(prompt_tokens=7, completion_tokens=3))


def ndjson(*objects) -> bytes:
    import json

    return b"".join(json.dumps(o).encode() + b"\n" for o in objects)


def ollama_client(handler: Callable[[httpx.Request], httpx.Response], **kwargs) -> OllamaClient:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return OllamaClient(
        "http://ollama.test", kwargs.pop("model", "qwen3:8b"), client=http, **kwargs
    )
