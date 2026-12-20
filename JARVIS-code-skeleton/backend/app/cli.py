"""Terminal chat with the local model: `python -m app.cli` (run from the backend folder).

Commands: /reset starts a new conversation, /health shows Ollama status, /exit quits.
"""

import asyncio
import sys
from collections.abc import Awaitable, Callable

from app.brain.context_manager import ContextManager
from app.brain.errors import ChatError
from app.brain.llm_client import OllamaClient
from app.brain.orchestrator import Orchestrator
from app.config import get_settings
from app.models.events import BackendEvent, ChatRequest, EventType

ReadLine = Callable[[str], Awaitable[str]]


class ConsoleEvents:
    """Event sink that prints streamed answer text as it arrives."""

    def __init__(self, write: Callable[[str], None]):
        self.write = write

    async def publish(self, event: BackendEvent) -> None:
        if event.type == EventType.ASSISTANT_DELTA:
            self.write(event.payload["text"])


async def run_chat_loop(
    orchestrator: Orchestrator, llm: OllamaClient, read_line: ReadLine, write: Callable[[str], None]
) -> None:
    conversation_id: str | None = None
    while True:
        try:
            line = (await read_line("Te> ")).strip()
        except EOFError:
            return
        if not line:
            continue
        if line in ("/exit", "/quit"):
            return
        if line == "/reset":
            conversation_id = None
            write("Új beszélgetés.\n")
            continue
        if line == "/health":
            health = await llm.health()
            write(f"{health.status}: {health.model} {health.detail or ''}\n")
            continue
        write("Jarvis> ")
        try:
            response = await orchestrator.chat(
                ChatRequest(text=line, conversation_id=conversation_id)
            )
        except ChatError as exc:
            write(f"\n[{exc.code}] {exc.message}\n")
            continue
        conversation_id = response.conversation_id
        write("\n")


async def main() -> int:
    # Hungarian ő/ű are not in Windows' default cp1252 console encoding, so force UTF-8.
    for stream in (sys.stdout, sys.stdin):
        stream.reconfigure(encoding="utf-8", errors="replace")

    def write(text: str) -> None:
        sys.stdout.write(text)
        sys.stdout.flush()

    settings = get_settings()
    llm = OllamaClient(
        settings.ollama_base_url,
        settings.ollama_model,
        think=settings.think_value(),
        num_ctx=settings.ollama_num_ctx,
        keep_alive=settings.ollama_keep_alive,
        timeout_seconds=settings.ollama_timeout_seconds,
    )
    try:
        health = await llm.health()
        if health.status != "available":
            write(f"Ollama: {health.status} (model {health.model}). {health.detail or ''}\n")
            return 1
        contexts = ContextManager(settings.context_max_messages, settings.context_max_chars)
        orchestrator = Orchestrator(llm, contexts, ConsoleEvents(write))
        write(f"J.A.R.V.I.S. CLI, model {health.model}. /reset, /health, /exit\n")
        await run_chat_loop(
            orchestrator, llm, lambda prompt: asyncio.to_thread(input, prompt), write
        )
        return 0
    finally:
        await llm.close()


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(main()))
    except KeyboardInterrupt:
        raise SystemExit(130) from None
