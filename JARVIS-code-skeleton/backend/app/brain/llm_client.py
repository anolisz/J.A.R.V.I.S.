import json
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Literal, Protocol

import httpx
from pydantic import BaseModel

from app.brain.errors import (
    LLMError,
    LLMRepetitionError,
    LLMResponseError,
    LLMTimeoutError,
    LLMUnavailableError,
    ModelNotInstalledError,
)
from app.config import Settings

logger = logging.getLogger("jarvis.llm")

Message = dict[str, str]


@dataclass(frozen=True)
class ChatStats:
    """Timing and token counts Ollama reports in the final chunk (durations are nanoseconds)."""

    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    load_ms: float | None = None
    eval_ms: float | None = None
    total_ms: float | None = None


@dataclass(frozen=True)
class ChatChunk:
    text: str = ""
    done: bool = False
    stats: ChatStats | None = None


class LLMHealth(BaseModel):
    status: Literal["available", "model_missing", "unavailable"]
    model: str
    detail: str | None = None

    @property
    def model_installed(self) -> bool | None:
        """None when the server could not be reached, so installation is unknown."""
        return None if self.status == "unavailable" else self.status == "available"


class LLMBackend(Protocol):
    """What the orchestrator needs from a model runtime (lets tests and other runtimes plug in)."""

    def chat_stream(self, messages: list[Message]) -> AsyncIterator[ChatChunk]: ...


def canonical_model_name(name: str) -> str:
    """Ollama treats `qwen3` and `qwen3:latest` as the same model."""
    name = name.strip().lower()
    return name if ":" in name.rsplit("/", 1)[-1] else f"{name}:latest"


def _ms(nanoseconds: Any) -> float | None:
    return nanoseconds / 1e6 if isinstance(nanoseconds, int | float) else None


def _int(value: Any) -> int | None:
    return value if isinstance(value, int) else None


class OllamaClient:
    """Thin async adapter for Ollama's native API (/api/tags, /api/chat, /api/ps)."""

    def __init__(
        self,
        base_url: str,
        model: str,
        *,
        think: bool | str | None = False,
        num_ctx: int = 4096,
        keep_alive: str = "10m",
        timeout_seconds: float = 120,
        options: dict[str, float | int] | None = None,
        client: httpx.AsyncClient | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.think = think
        self.num_ctx = num_ctx
        self.keep_alive = keep_alive
        self.options = dict(options or {})  # sampling overrides; empty = the model's own defaults
        # `read` is the max silence between two chunks, not the total answer time.
        self.timeout = httpx.Timeout(timeout_seconds, connect=3.0)
        self._owns_client = client is None
        self.client = client or httpx.AsyncClient()

    @classmethod
    def from_settings(
        cls, settings: Settings, model: str | None = None, client: httpx.AsyncClient | None = None
    ) -> "OllamaClient":
        sampling = {
            "temperature": settings.ollama_temperature,
            "top_p": settings.ollama_top_p,
            "top_k": settings.ollama_top_k,
            "repeat_penalty": settings.ollama_repeat_penalty,
        }
        return cls(
            settings.ollama_base_url,
            model or settings.ollama_model,
            think=settings.think_value(),
            num_ctx=settings.ollama_num_ctx,
            keep_alive=settings.ollama_keep_alive,
            timeout_seconds=settings.ollama_timeout_seconds,
            options={k: v for k, v in sampling.items() if v is not None},
            client=client,
        )

    # ---- discovery -------------------------------------------------------------------------
    async def installed_models(self) -> list[str]:
        data = await self._get_json("/api/tags")
        models = data.get("models", []) if isinstance(data, dict) else []
        names = [m.get("name") or m.get("model") for m in models if isinstance(m, dict)]
        return [n for n in names if isinstance(n, str)]

    async def running_models(self) -> list[dict[str, Any]]:
        """Models currently loaded (size vs size_vram shows how much runs on the GPU)."""
        try:
            data = await self._get_json("/api/ps")
        except LLMError:
            return []
        models = data.get("models", []) if isinstance(data, dict) else []
        return [m for m in models if isinstance(m, dict)]

    async def health(self) -> LLMHealth:
        try:
            installed = await self.installed_models()
        except LLMError as exc:
            return LLMHealth(status="unavailable", model=self.model, detail=exc.message)
        wanted = canonical_model_name(self.model)
        if wanted in {canonical_model_name(n) for n in installed}:
            return LLMHealth(status="available", model=self.model)
        return LLMHealth(
            status="model_missing",
            model=self.model,
            detail=f"Run: ollama pull {self.model}",
        )

    # ---- chat ------------------------------------------------------------------------------
    def _payload(self, messages: list[Message]) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "options": {"num_ctx": self.num_ctx, **self.options},
        }
        if self.keep_alive:
            payload["keep_alive"] = self.keep_alive
        if self.think is not None:
            payload["think"] = self.think
        return payload

    async def chat_stream(self, messages: list[Message]) -> AsyncIterator[ChatChunk]:
        """Yield answer chunks. Reasoning (`thinking`) is deliberately discarded.

        Closing the generator (or cancelling the task) closes the HTTP stream, which makes
        Ollama stop generating.
        """
        finished = False
        try:
            async with self.client.stream(
                "POST",
                f"{self.base_url}/api/chat",
                json=self._payload(messages),
                timeout=self.timeout,
            ) as response:
                if response.status_code != 200:
                    raise self._error(
                        response.status_code, (await response.aread()).decode(errors="replace")
                    )
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    chunk = self._parse_line(line)
                    finished = chunk.done
                    yield chunk
                    if finished:
                        return
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("Ollama did not respond in time.") from exc
        except httpx.HTTPError as exc:
            raise LLMUnavailableError(f"Cannot reach Ollama at {self.base_url}.") from exc
        if not finished:
            raise LLMResponseError("Ollama ended the stream before finishing the answer.")

    async def chat(self, messages: list[Message]) -> str:
        """Convenience for scripts: the complete answer as one string."""
        return "".join([chunk.text async for chunk in self.chat_stream(messages)])

    async def close(self) -> None:
        if self._owns_client:
            await self.client.aclose()

    # ---- internals -------------------------------------------------------------------------
    async def _get_json(self, path: str) -> Any:
        try:
            response = await self.client.get(f"{self.base_url}{path}", timeout=httpx.Timeout(5.0))
            response.raise_for_status()
            return response.json()
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("Ollama did not respond in time.") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise LLMUnavailableError(f"Cannot reach Ollama at {self.base_url}.") from exc

    def _parse_line(self, line: str) -> ChatChunk:
        try:
            data = json.loads(line)
        except ValueError as exc:
            raise LLMResponseError("Ollama sent a line that is not valid JSON.") from exc
        if not isinstance(data, dict):
            raise LLMResponseError("Ollama sent an unexpected response shape.")
        if "error" in data:  # errors can also arrive in the middle of a stream
            raise self._error(None, str(data["error"]))
        message = data.get("message")
        content = message.get("content") if isinstance(message, dict) else ""
        done = bool(data.get("done"))
        stats = None
        if done:
            stats = ChatStats(
                prompt_tokens=_int(data.get("prompt_eval_count")),
                completion_tokens=_int(data.get("eval_count")),
                load_ms=_ms(data.get("load_duration")),
                eval_ms=_ms(data.get("eval_duration")),
                total_ms=_ms(data.get("total_duration")),
            )
        return ChatChunk(text=content if isinstance(content, str) else "", done=done, stats=stats)

    def _error(self, status: int | None, body: str) -> LLMError:
        text = body
        try:
            parsed = json.loads(body)
            if isinstance(parsed, dict) and "error" in parsed:
                text = str(parsed["error"])
        except ValueError:
            pass
        text = text.strip()[:200]
        lowered = text.lower()
        if status == 404 or ("model" in lowered and "not found" in lowered):
            return ModelNotInstalledError(
                f"Model '{self.model}' is not installed. Run: ollama pull {self.model}"
            )
        if "token repeat limit" in lowered:
            return LLMRepetitionError(
                "The model got stuck repeating itself. Send the message again or rephrase it."
            )
        hint = " Try JARVIS_OLLAMA_THINK=default." if "think" in lowered else ""
        logger.warning("Ollama error status=%s text=%s", status, text)
        return LLMResponseError(f"Ollama returned an error: {text}{hint}")
